# Consultas de plantillas.
from sqlalchemy.orm import Session

from Reclutamiento.app.models.plantilla import Plantilla


class PlantillaRepository:
    @staticmethod
    def get_all(db: Session) -> list[Plantilla]:
        return db.query(Plantilla).order_by(Plantilla.created_at.desc()).all()

    @staticmethod
    def get_by_id(db: Session, plantilla_id: str) -> Plantilla | None:
        return db.get(Plantilla, plantilla_id)

    @staticmethod
    def guardar(db: Session, plantilla: Plantilla) -> Plantilla:
        db.add(plantilla)
        db.commit()
        db.refresh(plantilla)
        return plantilla

    @staticmethod
    def delete(db: Session, plantilla: Plantilla) -> None:
        db.delete(plantilla)
        db.commit()


__all__ = ["PlantillaRepository"]
