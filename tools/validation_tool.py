"""
ValidationTool - post-restore (or standalone) validation, plus a
Production-vs-QA comparison report, matching the "Validation" requirement
in the spec and the post_restore_validation logic in pg_restore.txt.

Design rationale
-----------------
Three clearly separated responsibilities:
  - `snapshot(server, database)` -> dict of raw counts (schema/table/
    extension/index counts + size). Internal building block, reusable
    anywhere two points in time need to be compared.
  - `validate(server, database)` -> takes ONE snapshot and wraps it in a
    ValidationResult. Useful standalone, e.g. "just check prod is healthy".
  - `compare(...)` -> diffs two snapshots (e.g. pre-restore source vs.
    post-restore target) and reports mismatches. This is what RestoreTool
    calls automatically after every restore, and it's the same building
    block your Future Scope (health monitoring, AI recommendations) will
    reuse for drift detection.
"""

from __future__ import annotations

from datetime import datetime

from database.connection_manager import ConnectionManager
from database.postgres_client import PostgresClient
from models.results import OperationStatus, ValidationResult
from models.server import ServerIdentifier
from tools.base_tool import BaseTool


class ValidationTool(BaseTool):
    operation_name = "validation"

    def __init__(self, connection_manager: ConnectionManager, postgres_client: PostgresClient) -> None:
        super().__init__()
        self._cm = connection_manager
        self._pg = postgres_client

    def _execute(self, server: ServerIdentifier, database: str, *, exclude_schemas: list[str] | None = None) -> ValidationResult:
        return self.validate(server, database, exclude_schemas=exclude_schemas)

    def snapshot(self, server: ServerIdentifier, database: str, *, exclude_schemas: list[str] | None = None) -> dict:
        """Capture raw counts for one database at one point in time."""
        exclude_schemas = exclude_schemas or []
        creds = self._cm.get_credentials(server)

        snap = {
            "schema_count": self._pg.get_schema_count(creds, database, server_name=server.server_name),
            "table_count": self._pg.get_table_count(creds, database, exclude_schemas, server_name=server.server_name),
            "extension_count": self._pg.get_extension_count(creds, database, server_name=server.server_name),
            "index_count": self._pg.get_index_count(creds, database, server_name=server.server_name),
            "size_bytes": self._pg.get_database_size_bytes(creds, database, server_name=server.server_name),
        }
        self._log.info("Snapshot for %s.%s: %s", server.server_name, database, snap)
        return snap

    def validate(self, server: ServerIdentifier, database: str, *, exclude_schemas: list[str] | None = None) -> ValidationResult:
        """Standalone health snapshot wrapped as a ValidationResult (no comparison, so no mismatches possible)."""
        snap = self.snapshot(server, database, exclude_schemas=exclude_schemas)
        now = datetime.utcnow()
        return ValidationResult(
            server_name=server.server_name,
            operation=self.operation_name,
            status=OperationStatus.SUCCESS,
            started_at=now,
            finished_at=now,
            message=f"Snapshot captured for '{database}'.",
            database=database,
            database_size_bytes=snap["size_bytes"],
            mismatches=[],
        )

    def compare(
        self,
        source_label: str,
        source_snapshot: dict,
        target_label: str,
        target_snapshot: dict,
        *,
        server_name: str,
        database: str,
    ) -> ValidationResult:
        """Diff two snapshots captured via `snapshot()` and report mismatches."""
        mismatches: list[str] = []
        for field in ("schema_count", "table_count", "extension_count", "index_count"):
            if source_snapshot.get(field) != target_snapshot.get(field):
                mismatches.append(
                    f"{field} mismatch: {source_label}={source_snapshot.get(field)} "
                    f"vs {target_label}={target_snapshot.get(field)}"
                )

        now = datetime.utcnow()
        return ValidationResult(
            server_name=server_name,
            operation=self.operation_name,
            status=OperationStatus.SUCCESS if not mismatches else OperationStatus.FAILURE,
            started_at=now,
            finished_at=now,
            message="Validation passed." if not mismatches else "Validation found mismatches.",
            database=database,
            schema_count_match=source_snapshot.get("schema_count") == target_snapshot.get("schema_count"),
            table_count_match=source_snapshot.get("table_count") == target_snapshot.get("table_count"),
            extension_count_match=source_snapshot.get("extension_count") == target_snapshot.get("extension_count"),
            index_count_match=source_snapshot.get("index_count") == target_snapshot.get("index_count"),
            database_size_bytes=target_snapshot.get("size_bytes"),
            mismatches=mismatches,
        )
