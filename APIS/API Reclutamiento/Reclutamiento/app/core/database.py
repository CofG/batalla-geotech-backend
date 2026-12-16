from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from Reclutamiento.app.core.config import DATABASE_URL, ESQUEMA_BD

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base para los modelos. Las tablas las crea migrations/001_esquema_inicial.sql (ver core/migraciones.py).
    Todas viven en el esquema ESQUEMA_BD (ej. reclutamiento.vacantes), también las referencias ForeignKey("vacantes.id").
    Las tablas y columnas están en español; cada atributo indica su columna, ej. mapped_column("titulo", ...)."""

    metadata = MetaData(schema=ESQUEMA_BD)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
