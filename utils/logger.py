"""
Centralized logging setup.

Design rationale
-----------------
A DBA agent's log IS its audit trail. If someone asks "who restored
pg-prod-eastus-01 to QA last Tuesday and did it succeed?", the answer must
be in the logs, not in memory. So every log line needs, at minimum:
    timestamp | level | server_name | operation | message

We use a `logging.LoggerAdapter` (`OperationLogger`) so calling code doesn't
have to repeat server_name/operation on every single call - it's bound once
per tool invocation and flows through automatically. This also means when
we add new tools later (Step 4 onward), they get consistent, structured
logs for free just by asking for a logger the same way.

Logs go to both:
  - console (human-readable, for local dev / interactive use)
  - a rotating file under logs/agent.log (for the audit trail)
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

LOG_FORMAT = (
    "%(asctime)s | %(levelname)-8s | server=%(server_name)s | "
    "op=%(operation)s | %(message)s"
)


class OperationLogger(logging.LoggerAdapter):
    """Injects server_name/operation into every log record automatically."""

    def process(self, msg, kwargs):
        kwargs.setdefault("extra", {})
        kwargs["extra"].setdefault("server_name", self.extra.get("server_name", "-"))
        kwargs["extra"].setdefault("operation", self.extra.get("operation", "-"))
        return msg, kwargs


def setup_logging(log_dir: str | Path = "logs", level: int = logging.INFO) -> None:
    """Call once, at application startup (main.py)."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(LOG_FORMAT)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "agent.log", maxBytes=10 * 1024 * 1024, backupCount=5
    )
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(console_handler)
    root.addHandler(file_handler)


def get_operation_logger(
    name: str, server_name: str = "-", operation: str = "-"
) -> OperationLogger:
    """
    Get a logger bound to a specific server/operation context.

    Usage:
        logger = get_operation_logger(__name__, server_name="pg-prod-eastus-01",
                                       operation="backup")
        logger.info("Starting backup")
        # -> ... | server=pg-prod-eastus-01 | op=backup | Starting backup
    """
    base_logger = logging.getLogger(name)
    return OperationLogger(base_logger, {"server_name": server_name, "operation": operation})
