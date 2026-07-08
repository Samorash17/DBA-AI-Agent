"""
Application configuration.

Design rationale
-----------------
This file is intentionally boring: it holds things that are safe to check
into a config file / set as plain env vars because they are NOT secrets -
Key Vault URI, binary paths, backup directory, default job parallelism,
log level. This mirrors your reference scripts' env vars (JOBS, FORMAT,
EXCLUDED_SCHEMAS, binary paths) MINUS anything credential-shaped
(PGPASSWORD never lives here).

We use pydantic-settings so values can come from environment variables OR
a .env file, with validation and type coercion for free (e.g. JOBS must be
a positive int, not just any string).
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Azure Key Vault (NOT the secrets themselves - just where to find them) ---
    key_vault_uri: str = Field(
        default="",
        description="e.g. https://my-dba-agent-kv.vault.azure.net/",
    )

    # --- PostgreSQL client binaries (matches your bash scripts' explicit paths) ---
    psql_path: str = "/usr/lib/postgresql/16/bin/psql"
    pg_dump_path: str = "/usr/lib/postgresql/16/bin/pg_dump"
    pg_restore_path: str = "/usr/lib/postgresql/16/bin/pg_restore"

    # --- Backup behaviour defaults ---
    backup_root_dir: str = "backups"
    default_format: str = Field(default="custom", description="pg_dump format: custom|directory|plain|tar")
    default_jobs: int = Field(default=4, ge=1)
    default_excluded_schemas: list[str] = Field(default_factory=lambda: ["datadog", "flyway", "public"])

    # --- Logging ---
    log_dir: str = "logs"
    log_level: str = "INFO"

    # --- Safety ---
    require_confirmation_for_destructive_ops: bool = True


settings = AppSettings()
