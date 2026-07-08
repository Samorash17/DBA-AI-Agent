"""
Result models returned by every tool (backup, restore, validation, and
whatever gets added later per the Future Scope section).

Design rationale
-----------------
Every DBA operation needs to answer the same questions afterward: did it
succeed, how long did it take, what server/database was affected, and what
are the operation-specific details? We model that as a common base
(`OperationResult`) that every tool-specific result extends, so:

  - the Executor / Planner can log/report on ANY tool result generically
  - the agent can say "operation X on server Y took Z seconds and
    succeeded/failed" without needing to know if X was a backup or restore
  - adding a new tool later (vacuum, health check, etc.) means adding one
    new result subclass, not touching the reporting logic
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class OperationStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"  # e.g. backup succeeded but metadata upload failed


class OperationResult(BaseModel):
    """Base class every tool-specific result inherits from."""

    server_name: str
    operation: str
    status: OperationStatus
    started_at: datetime
    finished_at: datetime
    message: str = ""

    @property
    def duration_seconds(self) -> float:
        return (self.finished_at - self.started_at).total_seconds()


class BackupResult(OperationResult):
    database: str
    backup_format: str
    backup_path: str = Field(description="Local or blob path where the dump was stored")
    backup_size_bytes: int | None = None


class RestoreResult(OperationResult):
    source_database: str
    target_database: str
    steps_completed: list[str] = Field(default_factory=list)
    steps_failed: list[str] = Field(default_factory=list)


class ValidationResult(OperationResult):
    database: str
    schema_count_match: bool | None = None
    table_count_match: bool | None = None
    row_count_matches: bool | None = None
    extension_count_match: bool | None = None
    index_count_match: bool | None = None
    database_size_bytes: int | None = None
    mismatches: list[str] = Field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.mismatches
