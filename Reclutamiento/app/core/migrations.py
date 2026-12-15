"""Aplica los scripts de backend/db/migrations/*.sql que falten (misma tabla de control que Node)."""
import logging
import re

from sqlalchemy import text

from Reclutamiento.app.core import config
from Reclutamiento.app.core.database import engine

log = logging.getLogger("reclutamiento.db")

GO_SPLIT = re.compile(r"^\s*GO\s*;?\s*$", re.IGNORECASE | re.MULTILINE)


def run_migrations() -> list[str]:
    applied_now: list[str] = []
    with engine.begin() as conn:
        conn.execute(text("""
            IF OBJECT_ID(N'dbo.schema_migrations', N'U') IS NULL
              CREATE TABLE dbo.schema_migrations (
                name        NVARCHAR(200) NOT NULL CONSTRAINT PK_schema_migrations PRIMARY KEY,
                applied_at  DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_schema_migrations_applied DEFAULT (SYSDATETIMEOFFSET())
              );"""))
        done = {row[0] for row in conn.execute(text("SELECT name FROM dbo.schema_migrations"))}

    for file in sorted(config.MIGRATIONS_DIR.glob("*.sql")):
        if file.name in done:
            continue
        sql = file.read_text(encoding="utf-8")
        with engine.begin() as conn:
            for batch in GO_SPLIT.split(sql):
                if batch.strip():
                    conn.exec_driver_sql(batch)
            conn.execute(text("INSERT INTO dbo.schema_migrations (name) VALUES (:n)"), {"n": file.name})
        log.info("Migración aplicada: %s", file.name)
        applied_now.append(file.name)
    return applied_now
