from typing import Any, Type

from sqlalchemy.orm import Session


class CrudRepository:
    """Operaciones comunes de persistencia para entidades administrativas."""

    @staticmethod
    def listar(db: Session, modelo: Type[Any]):
        return db.query(modelo).order_by(*modelo.__table__.primary_key.columns).all()

    @staticmethod
    def obtener(db: Session, modelo: Type[Any], identificador: int):
        return db.get(modelo, identificador)

    @staticmethod
    def crear(db: Session, entidad: Any):
        db.add(entidad)
        db.commit()
        db.refresh(entidad)
        return entidad

    @staticmethod
    def actualizar(db: Session, entidad: Any, datos: dict[str, Any]):
        for campo, valor in datos.items():
            setattr(entidad, campo, valor)
        db.commit()
        db.refresh(entidad)
        return entidad
