from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from Gestion_Usuarios.app.core.config import DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    """Base declarativa tipada para todos los modelos SQLAlchemy."""

    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
