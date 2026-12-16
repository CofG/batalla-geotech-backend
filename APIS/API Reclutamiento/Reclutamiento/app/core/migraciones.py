"""Crea el esquema y las tablas ejecutando los scripts de Reclutamiento/migrations (001, 002, ...).

Solo crea cosas dentro del esquema propio (ESQUEMA_BD); no toca las tablas que ya
existen en la base. Cada script se aplica una sola vez y queda anotado en
<esquema>.migraciones_aplicadas.
"""
import re
from pathlib import Path

from sqlalchemy import text

from Reclutamiento.app.core.config import ESQUEMA_BD
from Reclutamiento.app.core.database import engine

CARPETA = Path(__file__).resolve().parents[2] / "migrations"
SEPARADOR_GO = re.compile(r"^\s*GO\s*;?\s*$", re.IGNORECASE | re.MULTILINE)


def aplicar_migraciones() -> None:
    with engine.begin() as con:
        con.exec_driver_sql(f"IF SCHEMA_ID(N'{ESQUEMA_BD}') IS NULL EXEC (N'CREATE SCHEMA {ESQUEMA_BD}')")
        con.exec_driver_sql(f"""
            IF OBJECT_ID(N'{ESQUEMA_BD}.migraciones_aplicadas', N'U') IS NULL
              CREATE TABLE {ESQUEMA_BD}.migraciones_aplicadas (
                nombre      NVARCHAR(200) NOT NULL CONSTRAINT PK_migraciones_aplicadas PRIMARY KEY,
                aplicada_en DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_migraciones_aplicadas_en DEFAULT (SYSDATETIMEOFFSET())
              )""")
        aplicadas = set(con.execute(text(f"SELECT nombre FROM {ESQUEMA_BD}.migraciones_aplicadas")).scalars())

    for archivo in sorted(CARPETA.glob("*.sql")):
        if archivo.name in aplicadas:
            continue
        lotes = [l.strip() for l in SEPARADOR_GO.split(archivo.read_text(encoding="utf-8")) if l.strip()]
        with engine.begin() as con:  # todo el script o nada
            for lote in lotes:
                con.exec_driver_sql(lote)
            con.execute(text(f"INSERT INTO {ESQUEMA_BD}.migraciones_aplicadas (nombre) VALUES (:n)"), {"n": archivo.name})
        print(f"[db] Migración aplicada: {archivo.name}", flush=True)
