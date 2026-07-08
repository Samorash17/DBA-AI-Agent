"""
Azure Key Vault client - the ONLY place in the codebase allowed to
construct a ServerCredentials object.

Design rationale
-----------------
Naming convention: for server "pg-prod-eastus-01" we expect secrets named:
    pg-prod-eastus-01-hostname
    pg-prod-eastus-01-username
    pg-prod-eastus-01-password
    pg-prod-eastus-01-database
    pg-prod-eastus-01-port       (optional, defaults to 5432)
    pg-prod-eastus-01-sslmode    (optional, defaults to 'require')

This keeps Key Vault flat (no nested JSON secrets to parse) and makes
per-server secret rotation/access-policy scoping straightforward in Azure.

Authentication uses DefaultAzureCredential, which transparently supports
Managed Identity in production (no secrets in code/env at all) and falls
back to Azure CLI / environment credentials for local development - this
mirrors the AZCLI-based auth already used in your bash scripts
(AZCOPY_AUTO_LOGIN_TYPE=AZCLI).
"""

from __future__ import annotations

from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from pydantic import SecretStr

from models.server import ServerCredentials, ServerIdentifier
from utils.exceptions import CredentialError
from utils.logger import get_operation_logger


class KeyVaultClient:
    """Thin, focused wrapper around Azure Key Vault secret retrieval."""

    def __init__(self, vault_uri: str) -> None:
        if not vault_uri:
            raise CredentialError("KEY_VAULT_URI is not configured.")
        self._vault_uri = vault_uri
        self._credential = DefaultAzureCredential()
        self._client = SecretClient(vault_url=vault_uri, credential=self._credential)
        self._log = get_operation_logger(__name__, operation="keyvault_lookup")

    def _get_secret(self, name: str, *, required: bool = True, default: str | None = None) -> str | None:
        try:
            return self._client.get_secret(name).value
        except ResourceNotFoundError:
            if required:
                raise CredentialError(f"Secret '{name}' not found in Key Vault.")
            return default
        except Exception as exc:  # network/auth failures etc.
            raise CredentialError(f"Failed to retrieve secret '{name}': {exc}") from exc

    def get_credentials(self, server: ServerIdentifier) -> ServerCredentials:
        """
        Retrieve all connection secrets for a server. This is the ONLY
        function in the entire codebase that should ever be called to
        obtain a ServerCredentials instance.
        """
        name = server.server_name
        self._log = get_operation_logger(__name__, server_name=name, operation="keyvault_lookup")
        self._log.info("Retrieving credentials from Azure Key Vault")

        hostname = self._get_secret(f"{name}-hostname")
        username = self._get_secret(f"{name}-username")
        password = self._get_secret(f"{name}-password")
        database = self._get_secret(f"{name}-database", required=False, default="postgres")
        port_raw = self._get_secret(f"{name}-port", required=False, default="5432")
        ssl_mode = self._get_secret(f"{name}-sslmode", required=False, default="require")

        try:
            port = int(port_raw)
        except (TypeError, ValueError):
            raise CredentialError(f"Secret '{name}-port' is not a valid integer: {port_raw!r}")

        creds = ServerCredentials(
            hostname=hostname,
            username=username,
            password=SecretStr(password),
            database=database,
            port=port,
            ssl_mode=ssl_mode,
        )
        self._log.info("Credentials retrieved successfully: %s", creds.masked_dict())
        return creds
