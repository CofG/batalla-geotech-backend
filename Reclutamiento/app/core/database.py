"""Conexión a SQL Server con SQLAlchemy + pyodbc (igual que Centro_Costos y Gestión de Usuarios)."""
import re

import pyodbc
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from Reclutamiento.app.core import config


def pick_odbc_driver() -> str:
    """Usa el driver indicado en el .env o el más nuevo instalado (18, luego 17)."""
    if config.SQLSERVER_ODBC_DRIVER:
        return config.SQLSERVER_ODBC_DRIVER
    installed = [d for d in pyodbc.drivers() if re.match(r"ODBC Driver \d+ for SQL Server", d)]
    if not installed:
        raise RuntimeError(
            "No hay driver ODBC de SQL Server. Instale 'ODBC Driver 18 for SQL Server' de Microsoft."
        )
    return sorted(installed, key=lambda d: int(re.findall(r"\d+", d)[0]), reverse=True)[0]


def build_url(database: str | None = None) -> URL | str:
    if config.DATABASE_URL and database is None:
        return config.DATABASE_URL
    if not config.SQLSERVER_HOST:
        raise RuntimeError("Falta SQLSERVER_HOST en backend/.env (ver backend/.env.example).")

    host = config.SQLSERVER_HOST
    port = None if "\\" in host else config.SQLSERVER_PORT  # con instancia nombrada no va puerto
    query = {
        "driver": pick_odbc_driver(),
        "Encrypt": "yes" if config.SQLSERVER_ENCRYPT else "no",
    }
    if config.SQLSERVER_TRUST_CERT:
        query["TrustServerCertificate"] = "yes"

    common = {"host": host, "port": port, "database": database or config.SQLSERVER_DB, "query": query}
    if config.SQLSERVER_USER:
        return URL.create("mssql+pyodbc", username=config.SQLSERVER_USER,
                          password=config.SQLSERVER_PASSWORD, **common)
    # Sin usuario: autenticación de Windows (solo funciona dentro de la red de la empresa).
    query["Trusted_Connection"] = "yes"
    return URL.create("mssql+pyodbc", **common)


engine = create_engine(build_url(), pool_pre_ping=True, fast_executemany=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base declarativa para todos los modelos. Las tablas las crean las migraciones SQL."""


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ping_db() -> None:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
