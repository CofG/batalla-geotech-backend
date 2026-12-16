"""Rutas /api/templates (plantillas de convocatoria). Solo staff."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import requiere_staff
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.vacante import OkRespuesta, PlantillaEntrada, PlantillaEnvoltura, PlantillasEnvoltura
from Reclutamiento.app.services.plantilla_service import PlantillaService

router = APIRouter(prefix="/api/templates", tags=["Plantillas"])
OPCIONES = {"response_model_exclude_none": True}


@router.get("", response_model=PlantillasEnvoltura, **OPCIONES)
def listar(db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"templates": PlantillaService.listar(db)}


@router.post("", response_model=PlantillaEnvoltura, status_code=201, **OPCIONES)
def crear(datos: PlantillaEntrada, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(requiere_staff)):
    return {"template": PlantillaService.crear(db, datos, usuario)}


@router.put("/{plantilla_id}", response_model=PlantillaEnvoltura, **OPCIONES)
def actualizar(plantilla_id: str, datos: PlantillaEntrada, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"template": PlantillaService.actualizar(db, plantilla_id, datos)}


@router.delete("/{plantilla_id}", response_model=OkRespuesta)
def eliminar(plantilla_id: str, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    PlantillaService.eliminar(db, plantilla_id)
    return {"ok": True}
