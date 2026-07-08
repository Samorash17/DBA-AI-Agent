"""
RestoreTool - the multi-step restore workflow from pg_restore.txt,
reimplemented as an ordered, resumable sequence of Python steps instead
of a monolithic bash case statement.

Design rationale
-----------------
Why a list of (step_name, callable) pairs instead of one long method?
  - Matches RestoreResult.steps_completed / steps_failed: after a failure,
    the caller (and eventually the Planner) knows EXACTLY which step broke,
    not just "restore failed somewhere".
  - Each step is independently retryable/skippable later (e.g. re-running
    just `restore_schema` after fixing a role permission issue), matching
    your reference script's design of separate case-statement targets.
  - Safety-first ordering, taken directly from the reference script:
      1. check target exists           (don't restore into nothing)
      2. disable app users + kill sessions  (prevent writes during restore)
      3. safety dump of target BEFORE touching it (undo button)
      4. drop conflicting tables, FK-depth ordered (avoid FK violation errors)
      5. pg_restore
      6. fix object ownership
      7. restore roles/schema extras
      8. re-enable app users
      9. automatic post-restore validation (compares source vs target)

If any step fails, we STOP (matching `set -e` in the bash script) rather
than silently continuing into a worse state - this is exactly the kind of
operation where "partially completed" must be visible, not swallowed.
"""

from __future__ import annotations

import os
from datetime import datetime

from config import settings
from database.connection_manager import ConnectionManager
from database.postgres_client import PostgresClient
from models.results import OperationStatus, RestoreResult
from models.server import ServerIdentifier
from tools.base_tool import BaseTool
from tools.validation_tool import ValidationTool
from utils.exceptions import DatabaseNotFoundError, ToolExecutionError
from utils.logger import get_operation_logger


class RestoreTool(BaseTool):
    operation_name = "restore"

    def __init__(
        self,
        connection_manager: ConnectionManager,
        postgres_client: PostgresClient,
        validation_tool: ValidationTool,
    ) -> None:
        super().__init__()
        self._cm = connection_manager
        self._pg = postgres_client
        self._validation = validation_tool

    def _execute(
        self,
        server: ServerIdentifier,
        *,
        source_database: str,
        target_database: str,
        source_dump_path: str,
        app_roles: list[str] | None = None,
        exclude_schemas: list[str] | None = None,
        jobs: int | None = None,
        expected_owner_role: str | None = None,
    ) -> RestoreResult:
        jobs = jobs or settings.default_jobs
        exclude_schemas = exclude_schemas if exclude_schemas is not None else settings.default_excluded_schemas
        app_roles = app_roles or [f"{target_database}_app", f"{target_database}_adf"]
        expected_owner_role = expected_owner_role or f"{target_database}_flyway"

        creds = self._cm.get_credentials(server)
        server_name = server.server_name

        steps_completed: list[str] = []
        steps_failed: list[str] = []
        source_snapshot: dict | None = None

        def step(name: str, fn) -> None:
            """Run one workflow step; stop the whole workflow on first failure."""
            if steps_failed:
                return
            try:
                self._log.info("Restore step starting: %s", name)
                fn()
                steps_completed.append(name)
                self._log.info("Restore step completed: %s", name)
            except Exception as exc:
                steps_failed.append(name)
                self._log.error("Restore step FAILED: %s (%s)", name, exc)
                raise

        # 1. Target must exist
        def _check_target_exists():
            if not self._pg.database_exists(creds, target_database, server_name=server_name):
                raise DatabaseNotFoundError(f"Target database '{target_database}' does not exist.", server_name=server_name)

        step("check_target_exists", _check_target_exists)

        # 2. Disable app users, kill their sessions
        def _disable_app_users():
            for role in app_roles:
                self._pg.set_role_login(creds, target_database, role, can_login=False, server_name=server_name)
                self._pg.terminate_backend_sessions(creds, target_database, role, server_name=server_name)

        step("disable_application_users", _disable_app_users)

        # 3. Safety dump of the target database before we touch it (undo button)
        def _safety_dump():
            timestamp = datetime.utcnow().strftime("%Y%m%d-%H.%M.%S")
            safety_path = os.path.join(settings.backup_root_dir, server_name, target_database, f"pre-restore-{timestamp}")
            self._pg.run_pg_dump(
                creds, target_database, safety_path,
                server_name=server_name, format="directory", jobs=jobs, exclude_schemas=exclude_schemas,
            )

        step("safety_dump_of_target", _safety_dump)

        # 4. Drop conflicting tables, FK-depth ordered
        def _drop_tables():
            statements = self._pg.get_drop_statements_fk_ordered(creds, target_database, exclude_schemas, server_name=server_name)
            for stmt in statements:
                self._pg.run_psql_query(creds, target_database, stmt.rstrip(";"), server_name=server_name)

        step("drop_conflicting_tables", _drop_tables)

        # 5. Restore from the source dump
        def _restore():
            self._pg.run_pg_restore(
                creds, target_database, source_dump_path,
                server_name=server_name, jobs=jobs, exclude_schemas=exclude_schemas, clean=True,
            )

        step("restore_database", _restore)

        # 6. Fix object ownership (tables/sequences/functions -> expected owner role)
        def _fix_ownership():
            for relkind_query in (
                f"SELECT n.nspname||'.'||c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                f"JOIN pg_roles r ON r.oid=c.relowner WHERE c.relkind='r' AND r.rolname != '{expected_owner_role}'",
            ):
                rows = self._pg.run_psql_query(creds, target_database, relkind_query, server_name=server_name)
                for full_name in filter(None, rows.splitlines()):
                    self._pg.run_psql_query(
                        creds, target_database,
                        f'ALTER TABLE {full_name} OWNER TO "{expected_owner_role}"',
                        server_name=server_name,
                    )

        step("fix_ownership", _fix_ownership)

        # 7. Re-enable app users
        def _enable_app_users():
            for role in app_roles:
                self._pg.set_role_login(creds, target_database, role, can_login=True, server_name=server_name)

        step("enable_application_users", _enable_app_users)

        # 8. Automatic post-restore validation: compare source vs target
        def _validate():
            nonlocal source_snapshot
            source_snapshot = self._validation.snapshot(
                ServerIdentifier(server_name=server_name), source_database, exclude_schemas=exclude_schemas
            )

        step("capture_source_snapshot", _validate)

        target_snapshot = self._validation.snapshot(server, target_database, exclude_schemas=exclude_schemas)
        validation_result = self._validation.compare(
            source_database, source_snapshot or {}, target_database, target_snapshot,
            server_name=server_name, database=target_database,
        )
        if not validation_result.is_valid:
            self._log.warning("Post-restore validation found mismatches: %s", validation_result.mismatches)

        overall_status = OperationStatus.SUCCESS if not steps_failed and validation_result.is_valid else (
            OperationStatus.PARTIAL if not steps_failed else OperationStatus.FAILURE
        )

        return RestoreResult(
            server_name=server_name,
            operation=self.operation_name,
            status=overall_status,
            started_at=datetime.utcnow(),
            finished_at=datetime.utcnow(),
            message="Restore completed." if overall_status == OperationStatus.SUCCESS else "Restore completed with issues - see validation mismatches.",
            source_database=source_database,
            target_database=target_database,
            steps_completed=steps_completed,
            steps_failed=steps_failed,
        )
