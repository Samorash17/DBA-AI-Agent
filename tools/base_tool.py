"""
BaseTool - shared skeleton for every DBA tool.

Design rationale
-----------------
Every tool (backup, restore, validation, and future ones like vacuum or
health-check) needs the same three things: a start timestamp, structured
try/except/log around its core logic, and an end timestamp. Putting that
here means each concrete tool's `run()` method only contains DBA-domain
logic, not timing/logging boilerplate - and adding a new tool later means
subclassing this, not copy-pasting a try/except/log block.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from models.results import OperationResult, OperationStatus
from utils.logger import get_operation_logger


class BaseTool(ABC):
    operation_name: str = "unnamed_operation"

    def __init__(self) -> None:
        self._log = get_operation_logger(self.__class__.__module__, operation=self.operation_name)

    @abstractmethod
    def _execute(self, *args, **kwargs) -> OperationResult:
        """Concrete tools implement their DBA-domain logic here."""

    def run(self, *args, **kwargs) -> OperationResult:
        started_at = datetime.utcnow()
        try:
            result = self._execute(*args, **kwargs)
            result.started_at = started_at
            result.finished_at = datetime.utcnow()
            return result
        except Exception as exc:
            self._log.error("Tool %s failed: %s", self.operation_name, exc)
            raise
