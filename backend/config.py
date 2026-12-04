import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
DATA_DIR = BASE_DIR / "datos"
CSV_DIR = DATA_DIR / "csv"
MODEL_DIR = BASE_DIR / "modelos"

RAW_DB_URL = os.environ.get("DATABASE_URL", "").strip()
if RAW_DB_URL.startswith("postgres://"):
    RAW_DB_URL = "postgresql://" + RAW_DB_URL[len("postgres://"):]
DATABASE_URL = RAW_DB_URL

SQL_SERVER_DB = os.environ.get("SQL_SERVER_DB", "DW_SIDPOL").strip()
SQL_SERVER_HOST = os.environ.get("SQL_SERVER_HOST", "").strip()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
JWT_SECRET = os.environ.get("JWT_SECRET", "clave-local-sidpol-2026-cambiar-en-produccion").strip()
JWT_EXPIRE_HOURS = int(os.environ.get("JWT_EXPIRE_HOURS", "12"))

_origins = os.environ.get("ALLOWED_ORIGINS", "*").strip()
ALLOWED_ORIGINS = [o.strip() for o in _origins.split(",") if o.strip()] if _origins else ["*"]
