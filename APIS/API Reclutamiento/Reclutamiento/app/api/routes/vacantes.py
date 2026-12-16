"""Rutas /api/vacancies (convocatorias). Mismas URLs y respuestas que espera el frontend."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import requiere_staff, usuario_opcional
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.vacante import (
    EstadoEntrada, OkRespuesta, VacanteEntrada, VacanteEnvoltura, VacantesEnvoltura,
)
from Reclutamiento.app.services.vacante_service import VacanteService

router = APIRouter(prefix="/api/vacancies", tags=["Convocatorias"])
# exclude_none: los campos vacíos no se envían (igual que "undefined" en el backend anterior).
OPCIONES = {"response_model_exclude_none": True}


@router.get("", response_model=VacantesEnvoltura, **OPCIONES)
def listar(db: Session = Depends(get_db), usuario: UsuarioSesion | None = Depends(usuario_opcional)):
    """Público: solo convocatorias activas. Staff: todas, con respuestas correctas de los exámenes."""
    return {"vacancies": VacanteService.listar(db, usuario)}


@router.get("/{vacancy_id}", response_model=VacanteEnvoltura, **OPCIONES)
def obtener(vacancy_id: str, db: Session = Depends(get_db), usuario: UsuarioSesion | None = Depends(usuario_opcional)):
    return {"vacancy": VacanteService.obtener(db, vacancy_id, usuario)}


@router.post("", response_model=VacanteEnvoltura, status_code=201, **OPCIONES)
def crear(datos: VacanteEntrada, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(requiere_staff)):
    return {"vacancy": VacanteService.crear(db, datos, usuario)}


@router.put("/{vacancy_id}", response_model=VacanteEnvoltura, **OPCIONES)
def actualizar(vacancy_id: str, datos: VacanteEntrada, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(requiere_staff)):
    return {"vacancy": VacanteService.actualizar(db, vacancy_id, datos, usuario)}


@router.patch("/{vacancy_id}/status", response_model=VacanteEnvoltura, **OPCIONES)
def cambiar_estado(vacancy_id: str, datos: EstadoEntrada, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(requiere_staff)):
    return {"vacancy": VacanteService.cambiar_estado(db, vacancy_id, datos.status, usuario)}


@router.delete("/{vacancy_id}", response_model=OkRespuesta)
def eliminar(vacancy_id: str, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    VacanteService.eliminar(db, vacancy_id)
    return {"ok": True}
