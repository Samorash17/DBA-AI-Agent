"""
Custom exception hierarchy for the AI DBA Agent.

Design rationale
-----------------
We do NOT use bare `Exception` or generic `RuntimeError` anywhere in this
project. Every failure mode in a DBA agent falls into one of a small number
of categories, and the *category* determines how the Planner/Executor should
react later (retry, alert a human, abort immediately, etc.). Encoding that
in the type system now means Step 7 (the Planner) can do:

    try:
        ...
    except InfrastructureError:
        # transient - safe to retry with backoff
    except OperationalError:
        # expected DBA condition (e.g. DB missing) - report to user, don't retry
    except ValidationError:
        # data integrity concern - NEVER auto-retry, always surface to a human

All custom exceptions inherit from AgentError so a top-level handler can
still catch "anything our own code raised" separately from unexpected
third-party exceptions (which should NOT be silently swallowed).
"""

from __future__ import annotations


class AgentError(Exception):
    """Base class for every exception raised intentionally by our own code."""

    def __init__(self, message: str, *, server_name: str | None = None) -> None:
        self.server_name = server_name
        super().__init__(message)


class InfrastructureError(AgentError):
    """
    Something outside the database itself failed: Key Vault unreachable,
    network timeout, Azure Blob upload failure, subprocess binary missing.
    These are usually transient and may be safe to retry.
    """


class CredentialError(InfrastructureError):
    """Raised when credentials cannot be retrieved or are incomplete."""


class ConnectionError_(InfrastructureError):
    """Raised when a PostgreSQL connection cannot be established.

    Named with a trailing underscore to avoid shadowing the builtin
    ConnectionError while keeping it in our own hierarchy.
    """


class OperationalError(AgentError):
    """
    An expected DBA-domain failure: target database doesn't exist, a backup
    file wasn't found, active sessions blocked a drop, pg_dump/pg_restore
    exited non-zero. These are "the operation could not proceed", not bugs.
    """


class DatabaseNotFoundError(OperationalError):
    """Raised when a referenced database does not exist on the server."""


class ToolExecutionError(OperationalError):
    """Raised when an underlying command (pg_dump, pg_restore, psql) fails."""

    def __init__(
        self,
        message: str,
        *,
        server_name: str | None = None,
        exit_code: int | None = None,
        stderr: str | None = None,
    ) -> None:
        self.exit_code = exit_code
        self.stderr = stderr
        super().__init__(message, server_name=server_name)


class ValidationError(AgentError):
    """
    Raised when post-restore (or post-backup) validation detects a
    mismatch: row count differs, schema missing, extension missing, etc.
    Never auto-retried by the Planner.
    """


class PlanningError(AgentError):
    """Raised when the Planner cannot map a natural language request to a
    known, safe tool call (e.g. ambiguous or unsupported request)."""
