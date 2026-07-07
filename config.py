"""
=========================================================
AI Database Administrator
Configuration File
=========================================================
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ---------------------------------------------------------
# Load Environment Variables
# ---------------------------------------------------------

load_dotenv()

# ---------------------------------------------------------
# Project Paths
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

BACKUP_DIR = BASE_DIR / "backups"
LOG_DIR = BASE_DIR / "logs"
REPORT_DIR = BASE_DIR / "reports"
TEMP_DIR = BASE_DIR / "temp"

# Create directories automatically

BACKUP_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)
REPORT_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------
# Application
# ---------------------------------------------------------

APP_NAME = "AI Database Administrator"

VERSION = "1.0.0"

DEBUG = True

# ---------------------------------------------------------
# Logging
# ---------------------------------------------------------

LOG_LEVEL = "INFO"

LOG_FILE = LOG_DIR / "agent.log"

# ---------------------------------------------------------
# Azure Configuration
# ---------------------------------------------------------

AZURE_SUBSCRIPTION_ID = os.getenv("AZURE_SUBSCRIPTION_ID", "")

AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "")

AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID", "")

AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET", "")

KEY_VAULT_NAME = os.getenv("KEY_VAULT_NAME", "")

# ---------------------------------------------------------
# PostgreSQL Defaults
# ---------------------------------------------------------

DEFAULT_DATABASE = "postgres"

DEFAULT_PORT = 5432

SSL_MODE = "require"

CONNECTION_TIMEOUT = 30

# ---------------------------------------------------------
# Backup Configuration
# ---------------------------------------------------------

BACKUP_RETENTION_DAYS = 30

VERIFY_BACKUP = True

COMPRESS_BACKUP = True

BACKUP_FORMAT = "custom"

# ---------------------------------------------------------
# Monitoring Thresholds
# ---------------------------------------------------------

DISK_THRESHOLD = 80

CPU_THRESHOLD = 85

MEMORY_THRESHOLD = 90

CONNECTION_THRESHOLD = 80

TABLE_BLOAT_THRESHOLD = 25

# ---------------------------------------------------------
# pg_dump / pg_restore
# ---------------------------------------------------------

PG_DUMP_PATH = os.getenv("PG_DUMP_PATH", "pg_dump")

PG_RESTORE_PATH = os.getenv("PG_RESTORE_PATH", "pg_restore")

PSQL_PATH = os.getenv("PSQL_PATH", "psql")

# ---------------------------------------------------------
# LLM Configuration
# (Used Later)
# ---------------------------------------------------------

LLM_PROVIDER = "ollama"

MODEL_NAME = "qwen3:14b"

OLLAMA_URL = "http://localhost:11434/api/generate"

LLM_TIMEOUT = 120

TEMPERATURE = 0

MAX_TOKENS = 2048

# ---------------------------------------------------------
# Agent Configuration
# ---------------------------------------------------------

MAX_RETRIES = 3

ENABLE_CONFIRMATION = True

ALLOW_DESTRUCTIVE_OPERATIONS = False

# ---------------------------------------------------------
# Supported DBA Operations
# ---------------------------------------------------------

SUPPORTED_OPERATIONS = [

    "backup",

    "restore",

    "monitor",

    "create_user",

    "reset_password",

    "grant_permission",

    "revoke_permission",

    "disable_user",

    "vacuum",

    "analyze",

    "health_report",

    "table_size",

    "database_size"

]

# ---------------------------------------------------------
# Terminal UI
# ---------------------------------------------------------

BANNER = f"""

=========================================================
              {APP_NAME}
                     v{VERSION}
=========================================================

"""

PROMPT = "DBA> "