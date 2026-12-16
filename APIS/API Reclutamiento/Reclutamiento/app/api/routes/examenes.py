"""Rutas de exámenes. Mismas URLs que espera el frontend."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import requiere_staff, usuario_actual, usuario_opcional
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.postulacion import CalificacionEntrada, EnvioEnvoltura, EnvioExamenEntrada
from Reclutamiento.app.schemas.vacante import ExamenesEntrada, ExamenesEnvoltura
from Reclutamiento.app.services.examen_service import ExamenService

router = APIRouter(prefix="/api", tags=["Exámenes"])
OPCIONES = {"response_model_exclude_none": True}


@router.get("/vacancies/{vacancy_id}/exams", response_model=ExamenesEnvoltura, **OPCIONES)
def listar(vacancy_id: str, db: Session = Depends(get_db), usuario: UsuarioSesion | None = Depends(usuario_opcional)):
    """Staff: todos, con respuestas correctas. Postulante: sin respuestas y según el modo de acceso."""
    return {"exams": ExamenService.listar(db, vacancy_id, usuario)}


@router.put("/vacancies/{vacancy_id}/exams", response_model=ExamenesEnvoltura, **OPCIONES)
def guardar(vacancy_id: str, datos: ExamenesEntrada, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"exams": ExamenService.guardar(db, vacancy_id, datos.exams, datos.examAccessMode)}


@router.post("/applications/{postulacion_id}/exams/{examen_id}/submit", response_model=EnvioEnvoltura, status_code=201)
def rendir(postulacion_id: str, examen_id: str, datos: EnvioExamenEntrada,
           db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    return {"submission": ExamenService.rendir(db, postulacion_id, examen_id, usuario, datos)}


@router.patch("/submissions/{envio_id}/grade", response_model=EnvioEnvoltura)
def calificar(envio_id: str, datos: CalificacionEntrada, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"submission": ExamenService.calificar_manual(db, envio_id, datos)}
