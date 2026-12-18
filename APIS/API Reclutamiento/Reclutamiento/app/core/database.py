# Conexión a la base de datos.
from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from Reclutamiento.app.core.config import DATABASE_URL, ESQUEMA_BD

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    # Todos los modelos usan el esquema reclutamiento.
    metadata = MetaData(schema=ESQUEMA_BD)


# Abre una sesión por petición.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
