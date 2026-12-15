"""Configuración leída del .env de la carpeta backend (el mismo que usa Node)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[3]
ROOT_DIR = BACKEND_DIR.parent

# Prioridad: variables del sistema > backend/.env > .env de la raíz del proyecto.
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def env_bool(name: str, default: bool) -> bool:
    value = env(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "si", "sí")


# Conexión a SQL Server. RECLUTAMIENTO_DATABASE_URL (formato SQLAlchemy) tiene prioridad;
# si no está, se arma con las mismas variables SQLSERVER_* que usa el backend Node.
DATABASE_URL = env("RECLUTAMIENTO_DATABASE_URL")
SQLSERVER_HOST = env("SQLSERVER_HOST")
SQLSERVER_PORT = int(env("SQLSERVER_PORT", "1433") or 1433)
SQLSERVER_DB = env("SQLSERVER_DB", "Reclutamiento")
SQLSERVER_USER = env("SQLSERVER_USER")
SQLSERVER_PASSWORD = env("SQLSERVER_PASSWORD")
SQLSERVER_ENCRYPT = env_bool("SQLSERVER_ENCRYPT", True)
SQLSERVER_TRUST_CERT = env_bool("SQLSERVER_TRUST_CERT", False)
SQLSERVER_ODBC_DRIVER = env("SQLSERVER_ODBC_DRIVER")

MIGRATIONS_DIR = BACKEND_DIR / "db" / "migrations"

FASTAPI_PORT = int(env("FASTAPI_PORT", "8000") or 8000)
IS_PRODUCTION = env("NODE_ENV") == "production"
