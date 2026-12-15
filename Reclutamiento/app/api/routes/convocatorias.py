"""Rutas de convocatorias y sus exámenes (mismas URL y respuestas que backend/routes/recruitmentRoutes.ts)."""
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import enforce_csrf_for_cookies, get_db, optional_user, require_staff
from Reclutamiento.app.core.http import client_ip, read_json
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services.convocatoria_service import ConvocatoriaService

# Convocatorias con imágenes en base64: mismo límite de 15 MB que Node.
MAX_VACANCY_BYTES = 15 * 1024 * 1024

router = APIRouter(prefix="/api/vacancies", tags=["Convocatorias"], dependencies=[Depends(enforce_csrf_for_cookies)])


@router.get("", summary="Listar convocatorias")
def listar(db: Session = Depends(get_db), user: UsuarioSesion | None = Depends(optional_user)):
    return {"vacancies": ConvocatoriaService.list_vacancies(db, user)}


@router.get("/{vacancy_id}", summary="Detalle de una convocatoria")
def detalle(vacancy_id: str, db: Session = Depends(get_db), user: UsuarioSesion | None = Depends(optional_user)):
    return {"vacancy": ConvocatoriaService.get_vacancy(db, vacancy_id, user)}


@router.post("", summary="Crear convocatoria")
async def crear(request: Request, db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request, MAX_VACANCY_BYTES)
    vacancy = await run_in_threadpool(ConvocatoriaService.create_vacancy, db, data, user)
    return JSONResponse(status_code=201, content={"vacancy": vacancy})


@router.put("/{vacancy_id}", summary="Editar convocatoria")
async def editar(vacancy_id: str, request: Request, db: Session = Depends(get_db),
                 user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request, MAX_VACANCY_BYTES)
    return {"vacancy": await run_in_threadpool(ConvocatoriaService.update_vacancy, db, vacancy_id, data, user)}


@router.patch("/{vacancy_id}/status", summary="Cambiar estado de la convocatoria")
async def cambiar_estado(vacancy_id: str, request: Request, db: Session = Depends(get_db),
                         user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request)
    vacancy = await run_in_threadpool(ConvocatoriaService.update_vacancy_status, db, vacancy_id, data.get("status"), user)
    return {"vacancy": vacancy}


@router.delete("/{vacancy_id}", summary="Eliminar convocatoria")
async def eliminar(vacancy_id: str, request: Request, db: Session = Depends(get_db),
                   user: UsuarioSesion = Depends(require_staff)):
    await run_in_threadpool(ConvocatoriaService.delete_vacancy, db, vacancy_id, user, client_ip(request))
    return {"ok": True}


@router.get("/{vacancy_id}/exams", summary="Exámenes de la convocatoria")
def examenes(vacancy_id: str, db: Session = Depends(get_db), user: UsuarioSesion | None = Depends(optional_user)):
    return {"exams": ConvocatoriaService.get_exams(db, vacancy_id, user)}


@router.put("/{vacancy_id}/exams", summary="Guardar exámenes de la convocatoria")
async def guardar_examenes(vacancy_id: str, request: Request, db: Session = Depends(get_db),
                           _user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request)
    exams = data.get("exams") if isinstance(data.get("exams"), list) else []
    result = await run_in_threadpool(ConvocatoriaService.replace_exams, db, vacancy_id, exams, data.get("examAccessMode"))
    return {"exams": result}
