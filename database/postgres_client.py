"""
PostgresClient - the ONLY module that shells out to psql/pg_dump/pg_restore.

Design rationale
-----------------
Every subprocess call in this file:
  - takes ServerCredentials (never a raw connection string with password
    embedded - Azure PG requires SSL, and building "postgres://user:pass@..."
    strings is exactly the kind of thing that ends up in a stack trace/log)
  - injects the password ONLY via the env dict from ConnectionManager
  - captures stdout/stderr and raises ToolExecutionError with the exit
    code and stderr on failure, instead of letting `subprocess` raise its
    own generic CalledProcessError
  - never prints the command with the password in it (unlike the bash
    scripts' `echo "$PSQL ..."` debug lines - fine in a private CI log,
    NOT fine once an LLM might see agent stdout/logs)

This class intentionally has NO knowledge of "why" a query is being run -
that's the tools/ layer's job. This file only knows "how to run psql/
pg_dump/pg_restore safely and report the outcome".
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from config import settings
from database.connection_manager import ConnectionManager
from models.server import ServerCredentials
from utils.exceptions import ToolExecutionError
from utils.logger import get_operation_logger

_log = get_operation_logger(__name__, operation="postgres_client")


@dataclass
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str


class PostgresClient:
    def __init__(self, connection_manager: ConnectionManager) -> None:
        self._cm = connection_manager

    # ------------------------------------------------------------------
    # Low-level command runner
    # ------------------------------------------------------------------
    def _run(self, args: list[str], creds: ServerCredentials, *, server_name: str, operation: str) -> CommandResult:
        log = get_operation_logger(__name__, server_name=server_name, operation=operation)
        env = self._cm.build_subprocess_env(creds)
        # Never log the full args if they could ever contain a secret (they won't,
        # since password only travels via env) but keep this defensive comment as
        # a reminder for anyone extending this method.
        log.info("Running: %s", " ".join(a if not a.startswith("--password") else "***" for a in args))
        proc = subprocess.run(args, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            log.error("Command failed (exit %s): %s", proc.returncode, proc.stderr.strip()[:2000])
            raise ToolExecutionError(
                f"Command failed: {args[0]}",
                server_name=server_name,
                exit_code=proc.returncode,
                stderr=proc.stderr,
            )
        return CommandResult(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)

    def run_psql_query(
        self,
        creds: ServerCredentials,
        database: str,
        query: str,
        *,
        server_name: str,
        csv_output: bool = False,
    ) -> str:
        """Run a single SQL statement via psql and return stdout."""
        args = [
            settings.psql_path,
            "-U", creds.username,
            "-h", creds.hostname,
            "-p", str(creds.port),
            "-d", database,
        ]
        if csv_output:
            args += ["-c", f"\\COPY ({query}) TO STDOUT WITH CSV HEADER"]
        else:
            args += ["-tAc", query]
        result = self._run(args, creds, server_name=server_name, operation="psql_query")
        return result.stdout

    def run_psql_file(self, creds: ServerCredentials, database: str, sql_file: str, *, server_name: str) -> CommandResult:
        args = [settings.psql_path, "-U", creds.username, "-h", creds.hostname, "-p", str(creds.port), "-d", database, "-f", sql_file]
        return self._run(args, creds, server_name=server_name, operation="psql_file")

    # ------------------------------------------------------------------
    # Higher-level domain operations
    # ------------------------------------------------------------------
    def database_exists(self, creds: ServerCredentials, database: str, *, server_name: str) -> bool:
        result = self.run_psql_query(
            creds, "postgres",
            f"SELECT 1 FROM pg_database WHERE datname = '{database}';",
            server_name=server_name,
        )
        return result.strip() == "1"

    def terminate_backend_sessions(self, creds: ServerCredentials, database: str, role: str, *, server_name: str) -> None:
        query = (
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            f"WHERE usename = '{role}' AND datname = '{database}' AND pid <> pg_backend_pid();"
        )
        self.run_psql_query(creds, "postgres", query, server_name=server_name)

    def set_role_login(self, creds: ServerCredentials, database: str, role: str, *, can_login: bool, server_name: str) -> None:
        clause = "LOGIN" if can_login else "NOLOGIN"
        self.run_psql_query(creds, database, f"ALTER ROLE {role} {clause};", server_name=server_name)

    def run_pg_dump(
        self,
        creds: ServerCredentials,
        database: str,
        output_path: str,
        *,
        server_name: str,
        format: str = "custom",
        jobs: int = 4,
        exclude_schemas: list[str] | None = None,
        schema_only: bool = False,
    ) -> CommandResult:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        args = [
            settings.pg_dump_path,
            "-d", database,
            "--verbose", "--no-owner", "--no-privileges",
            "-U", creds.username,
            "-h", creds.hostname,
            "-p", str(creds.port),
        ]
        if schema_only:
            args.append("--schema-only")
        else:
            args += ["--format", format, "--jobs", str(jobs)]
        for schema in exclude_schemas or []:
            args.append(f"--exclude-schema={schema}")
        args += ["-f", output_path]
        return self._run(args, creds, server_name=server_name, operation="pg_dump")

    def run_pg_restore(
        self,
        creds: ServerCredentials,
        database: str,
        input_path: str,
        *,
        server_name: str,
        jobs: int = 4,
        exclude_schemas: list[str] | None = None,
        clean: bool = True,
    ) -> CommandResult:
        args = [
            settings.pg_restore_path,
            "-Fd", "--verbose",
            "-U", creds.username,
            "-h", creds.hostname,
            "-p", str(creds.port),
            "--no-privileges", "--no-owner",
            "--jobs", str(jobs),
            "-d", database,
        ]
        if clean:
            args += ["--clean", "--if-exists"]
        for schema in exclude_schemas or []:
            args.append(f"--exclude-schema={schema}")
        args.append(input_path)
        return self._run(args, creds, server_name=server_name, operation="pg_restore")

    def get_drop_statements_fk_ordered(self, creds: ServerCredentials, database: str, exclude_schemas: list[str], *, server_name: str) -> list[str]:
        """
        Recreates the FK-depth-ordered DROP TABLE generation from your
        pg_restore.txt reference script, so tables with foreign key
        dependents are dropped in the correct order (deepest dependents first).
        """
        excluded_sql_list = ",".join(f"'{s}'" for s in exclude_schemas) or "''"
        query = f"""
        WITH fk_dependencies AS (
            SELECT conrelid AS child_oid, confrelid AS parent_oid
            FROM pg_constraint WHERE contype = 'f'
        ), tables AS (
            SELECT c.oid, n.nspname AS schemaname, c.relname AS tablename
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind = 'r' AND n.nspname NOT IN ({excluded_sql_list})
        ), dependency_order AS (
            SELECT t.oid, t.schemaname, t.tablename, COALESCE(d.depth, 0) AS depth
            FROM tables t
            LEFT JOIN (
                WITH RECURSIVE dep_tree(oid, depth) AS (
                    SELECT conrelid, 0 FROM pg_constraint WHERE contype = 'f'
                    UNION
                    SELECT pc.conrelid, dt.depth + 1
                    FROM pg_constraint pc JOIN dep_tree dt ON pc.confrelid = dt.oid
                    WHERE pc.contype = 'f'
                )
                SELECT oid, MAX(depth) AS depth FROM dep_tree GROUP BY oid
            ) d ON t.oid = d.oid
        )
        SELECT 'DROP TABLE IF EXISTS "' || schemaname || '"."' || tablename || '" CASCADE;'
        FROM dependency_order ORDER BY depth DESC, schemaname, tablename;
        """
        output = self.run_psql_query(creds, database, query, server_name=server_name)
        return [line for line in output.splitlines() if line.strip()]

    def get_metadata_snapshot(self, creds: ServerCredentials, database: str, *, server_name: str) -> dict[str, str]:
        """Returns raw CSV text per metadata query, matching the reference scripts' metadata exports."""
        queries = {
            "pg_extension": "SELECT * FROM pg_extension",
            "row_count": (
                "SELECT s.schemaname, s.relname AS table_name, "
                "pg_size_pretty(pg_total_relation_size(s.relid)) AS total_size, "
                "t.n_live_tup AS row_count FROM pg_catalog.pg_statio_user_tables s "
                "JOIN pg_catalog.pg_stat_user_tables t ON s.relid = t.relid "
                "ORDER BY pg_total_relation_size(s.relid) DESC"
            ),
        }
        return {name: self.run_psql_query(creds, database, q, server_name=server_name, csv_output=True) for name, q in queries.items()}

    def get_database_size_bytes(self, creds: ServerCredentials, database: str, *, server_name: str) -> int:
        result = self.run_psql_query(creds, database, f"SELECT pg_database_size('{database}');", server_name=server_name)
        return int(result.strip())

    def get_table_count(self, creds: ServerCredentials, database: str, exclude_schemas: list[str], *, server_name: str) -> int:
        excluded_sql_list = ",".join(f"'{s}'" for s in exclude_schemas) or "''"
        query = f"SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ({excluded_sql_list});"
        return int(self.run_psql_query(creds, database, query, server_name=server_name).strip())

    def get_schema_count(self, creds: ServerCredentials, database: str, *, server_name: str) -> int:
        query = "SELECT count(*) FROM pg_namespace WHERE nspname NOT IN ('pg_catalog', 'information_schema');"
        return int(self.run_psql_query(creds, database, query, server_name=server_name).strip())

    def get_extension_count(self, creds: ServerCredentials, database: str, *, server_name: str) -> int:
        return int(self.run_psql_query(creds, database, "SELECT count(*) FROM pg_extension;", server_name=server_name).strip())

    def get_index_count(self, creds: ServerCredentials, database: str, *, server_name: str) -> int:
        query = "SELECT count(*) FROM pg_class WHERE relkind = 'i';"
        return int(self.run_psql_query(creds, database, query, server_name=server_name).strip())
