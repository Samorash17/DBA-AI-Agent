"""
Connection Manager - the gatekeeper between "a server name" and
"usable, secret-bearing connection parameters".

Design rationale
-----------------
Why cache credentials at all, and why with a short TTL (not forever, not
never)?
  - Never: every single psql/pg_dump/pg_restore call during a multi-step
    restore workflow (7+ steps) would hit Key Vault again - slow, and
    Key Vault has request quotas.
  - Forever: a rotated/revoked password would keep being used for the
    lifetime of the process - a security problem.
  - Short TTL (default 10 min, configurable): long enough to cover one
    full workflow invocation, short enough that a credential rotation is
    picked up on the next agent run/operation without a restart.

The cache lives ONLY inside this class, in memory, never persisted to
disk or logs. This class - not azure/keyvault_client.py directly - is
what the tools/ layer is allowed to depend on, so credential lifecycle
policy stays in exactly one place.
"""

from __future__ import annotations

import os
import time

from azure_integration.keyvault_client import KeyVaultClient
from models.server import ServerCredentials, ServerIdentifier
from utils.logger import get_operation_logger

_DEFAULT_TTL_SECONDS = 600


class ConnectionManager:
    def __init__(self, keyvault_client: KeyVaultClient, cache_ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> None:
        self._keyvault_client = keyvault_client
        self._cache_ttl = cache_ttl_seconds
        self._cache: dict[str, tuple[float, ServerCredentials]] = {}
        self._log = get_operation_logger(__name__, operation="connection_manager")

    def get_credentials(self, server: ServerIdentifier) -> ServerCredentials:
        cached = self._cache.get(server.server_name)
        if cached is not None:
            cached_at, creds = cached
            if time.time() - cached_at < self._cache_ttl:
                self._log.debug("Using cached credentials for %s", server.server_name)
                return creds

        creds = self._keyvault_client.get_credentials(server)
        self._cache[server.server_name] = (time.time(), creds)
        return creds

    def invalidate(self, server: ServerIdentifier) -> None:
        """Call after a credential-related failure to force a fresh Key Vault lookup."""
        self._cache.pop(server.server_name, None)

    @staticmethod
    def build_subprocess_env(creds: ServerCredentials) -> dict[str, str]:
        """
        Build the environment dict for subprocess calls to psql/pg_dump/
        pg_restore. PGPASSWORD is injected here and ONLY here, at the last
        possible moment before a subprocess call - never written to a file,
        never logged, never returned anywhere else.
        """
        env = os.environ.copy()
        env["PGPASSWORD"] = creds.password.get_secret_value()
        return env
