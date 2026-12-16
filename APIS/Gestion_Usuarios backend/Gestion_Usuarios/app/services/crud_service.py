from typing import Any, Type

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Gestion_Usuarios.app.repositories.crud_repository import CrudRepository


class CrudService:
    @staticmethod
    def listar(db: Session, modelo: Type[Any]):
        return CrudRepository.listar(db, modelo)

    @staticmethod
    def obtener(db: Session, modelo: Type[Any], identificador: int, nombre: str):
        entidad = CrudRepository.obtener(db, modelo, identificador)
        if not entidad:
            raise HTTPException(status_code=404, detail=f"{nombre} no encontrado")
        return entidad

    @staticmethod
    def crear(db: Session, modelo: Type[Any], datos, nombre: str):
        try:
            return CrudRepository.crear(db, modelo(**datos.model_dump()))
        except Exception:
            db.rollback()
            raise HTTPException(status_code=409, detail=f"No se pudo crear {nombre.lower()}")

    @staticmethod
    def actualizar(db: Session, modelo: Type[Any], identificador: int, datos, nombre: str):
        entidad = CrudService.obtener(db, modelo, identificador, nombre)
        try:
            return CrudRepository.actualizar(db, entidad, datos.model_dump(exclude_unset=True))
        except Exception:
            db.rollback()
            raise HTTPException(status_code=409, detail=f"No se pudo actualizar {nombre.lower()}")

    @staticmethod
    def desactivar(db: Session, modelo: Type[Any], identificador: int, nombre: str):
        entidad = CrudService.obtener(db, modelo, identificador, nombre)
        entidad.activo = False
        db.commit()
        return {"detalle": f"{nombre} desactivado"}
