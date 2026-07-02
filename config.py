 """
Application Configuration
"""

from pathlib import Path
import os

# --------------------------------------------------
# Project Paths
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

LOG_DIR = BASE_DIR / "logs"

BACKUP_DIR = BASE_DIR / "backups"

REPORT_DIR = BASE_DIR / "reports"

# --------------------------------------------------
# PostgreSQL
# --------------------------------------------------

DB_HOST = os.getenv("DB_HOST", "localhost")

DB_PORT = int(os.getenv("DB_PORT", 5432))

DB_NAME = os.getenv("DB_NAME", "postgres")

DB_USER = os.getenv("DB_USER", "postgres")

DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# --------------------------------------------------
# LLM
# (Will be used later)
# --------------------------------------------------

LLM_PROVIDER = "ollama"

MODEL_NAME = "qwen3:14b"

OLLAMA_URL = "http://localhost:11434/api/generate"

# --------------------------------------------------
# Logging
# --------------------------------------------------

LOG_LEVEL = "INFO"

# --------------------------------------------------
# Monitoring
# --------------------------------------------------

DISK_THRESHOLD = 80

CPU_THRESHOLD = 85

MEMORY_THRESHOLD = 90

# --------------------------------------------------
# Backup
# --------------------------------------------------

BACKUP_RETENTION_DAYS = 30

COMPRESS_BACKUP = True

VERIFY_BACKUP = True