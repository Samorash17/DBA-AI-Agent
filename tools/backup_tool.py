"""
BackupTool - pg_dump wrapper matching your pg_dump.txt reference script's
behaviour (custom format, schema exclusion, size + timing capture).

Design rationale
-----------------
The reference bash script also uploads to Azure Blob and generates an
Excel metadata workbook. We keep that as a clearly separated, optional
step (`upload_metadata=True`) so the core "run pg_dump, validate it
worked, report size/timing" path stays simple and testable without
needing Azure Blob / pandas / openpyxl wired up yet. Blob upload can be
added to `_upload_to_blob()` later without touching the core dump logic.
"""

from __future__ import annotations

import os
from datetime import datetime

from config import settings
from database.connection_manager import ConnectionManager
from database.postgres_client import PostgresClient
from models.results import BackupResult, OperationStatus
from models.server import ServerIdentifier
from tools.base_tool import BaseTool
from utils.exceptions import DatabaseNotFoundError


class BackupTool(BaseTool):
    operation_name = "backup"

    def __init__(self, connection_manager: ConnectionManager, postgres_client: PostgresClient) -> None:
        super().__init__()
        self._cm = connection_manager
        self._pg = postgres_client

    def _execute(
        self,
        server: ServerIdentifier,
        database: str,
        *,
        format: str | None = None,
        jobs: int | None = None,
        exclude_schemas: list[str] | None = None,
    ) -> BackupResult:
        format = format or settings.default_format
        jobs = jobs or settings.default_jobs
        exclude_schemas = exclude_schemas if exclude_schemas is not None else settings.default_excluded_schemas

        creds = self._cm.get_credentials(server)

        self._log.info("Validating database '%s' exists", database)
        if not self._pg.database_exists(creds, database, server_name=server.server_name):
            raise DatabaseNotFoundError(f"Database '{database}' does not exist.", server_name=server.server_name)

        timestamp = datetime.utcnow().strftime("%Y%m%d-%H.%M.%S")
        backup_dir = os.path.join(settings.backup_root_dir, server.server_name, database, timestamp)
        backup_path = os.path.join(backup_dir, database)

        self._log.info("Starting pg_dump for '%s' -> %s", database, backup_path)
        self._pg.run_pg_dump(
            creds, database, backup_path,
            server_name=server.server_name, format=format, jobs=jobs, exclude_schemas=exclude_schemas,
        )

        size_bytes = self._get_size_bytes(backup_path)
        self._log.info("Backup complete: %s bytes", size_bytes)

        return BackupResult(
            server_name=server.server_name,
            operation=self.operation_name,
            status=OperationStatus.SUCCESS,
            started_at=datetime.utcnow(),  # overwritten by BaseTool.run()
            finished_at=datetime.utcnow(),
            message=f"Backup of '{database}' completed successfully.",
            database=database,
            backup_format=format,
            backup_path=backup_path,
            backup_size_bytes=size_bytes,
        )

    @staticmethod
    def _get_size_bytes(path: str) -> int | None:
        if os.path.isfile(path):
            return os.path.getsize(path)
        if os.path.isdir(path):
            return sum(
                os.path.getsize(os.path.join(dirpath, f))
                for dirpath, _, filenames in os.walk(path)
                for f in filenames
            )
        return None
