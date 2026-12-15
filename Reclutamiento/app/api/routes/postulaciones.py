"""Rutas de postulaciones, documentos y evaluaciones rendidas (mismas URL y respuestas que Node)."""
import math

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import enforce_csrf_for_cookies, get_db, require_staff, require_user
from Reclutamiento.app.core.archivos import content_disposition
from Reclutamiento.app.core.http import read_json
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services.postulacion_service import PostulacionService, js_number

# Postulación y subsanación llevan archivos en base64: mismo límite de 15 MB que Node.
MAX_FILE_BODY_BYTES = 15 * 1024 * 1024

router = APIRouter(prefix="/api", tags=["Postulaciones"], dependencies=[Depends(enforce_csrf_for_cookies)])


def _page_param(raw: str | None, maximum: int | None = None) -> int | None:
    """?limit / ?offset opcionales, igual que Node (sin parámetros = todo)."""
    value = js_number(raw) if raw is not None else math.nan
    if math.isnan(value) or math.isinf(value) or value <= 0:
        return None
    value = math.floor(value)
    return min(maximum, value) if maximum else value


@router.get("/applications", summary="Listar postulaciones (las propias, o todas si es Empresa / TI)")
def listar(request: Request, db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_user)):
    q = request.query_params
    vacancy_id = q.get("vacancyId")
    limit = _page_param(q.get("limit"), 200)
    offset = _page_param(q.get("offset"))
    return {"applications": PostulacionService.list_applications(db, user, vacancy_id, limit, offset)}


@router.post("/applications", summary="Postular a una convocatoria")
async def postular(request: Request, db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_user)):
    data = await read_json(request, MAX_FILE_BODY_BYTES)
    application = await run_in_threadpool(PostulacionService.create_application, db, user, data)
    return JSONResponse(status_code=201, content={"application": application})


@router.patch("/applications/{application_id}/stage-status", summary="Cambiar etapa o estado")
async def cambiar_etapa(application_id: str, request: Request, db: Session = Depends(get_db),
                        user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request)
    app = await run_in_threadpool(PostulacionService.update_stage_or_status, db, application_id, data, user)
    return {"application": app}


@router.delete("/applications/{application_id}", summary="Retirar o eliminar postulación")
def eliminar(application_id: str, db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_user)):
    PostulacionService.delete_application(db, application_id, user)
    return {"ok": True}


@router.patch("/applications/{application_id}/documents/{document_id}/review", summary="Revisar documento")
async def revisar_documento(application_id: str, document_id: str, request: Request,
                            db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request)
    app = await run_in_threadpool(PostulacionService.review_document, db, application_id, document_id, user, data)
    return {"application": app}


@router.post("/applications/{application_id}/documents/{document_id}/resubmit", summary="Subsanar documento")
async def subsanar_documento(application_id: str, document_id: str, request: Request,
                             db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_user)):
    data = await read_json(request, MAX_FILE_BODY_BYTES)
    app = await run_in_threadpool(PostulacionService.resubmit_document, db, application_id, document_id, user, data)
    return {"application": app}


@router.get("/applications/{application_id}/documents/{document_id}/file", summary="Ver o descargar documento")
def archivo(application_id: str, document_id: str, request: Request, db: Session = Depends(get_db),
            user: UsuarioSesion = Depends(require_user)):
    name, mime, content = PostulacionService.document_file(db, application_id, document_id, user)
    if content is None:
        # Ya no se redirige a enlaces externos (riesgo de phishing).
        return JSONResponse(status_code=404, content={"error": "El archivo no tiene vista previa disponible."})
    inline = request.query_params.get("download") != "1" and (
        mime == "application/pdf" or mime.startswith("image/"))
    return Response(content=content, media_type=mime, headers={
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": content_disposition(name, inline),
        # Documentos personales: que ningún proxy ni el navegador los guarde en caché.
        "Cache-Control": "private, no-store",
    })


@router.post("/applications/{application_id}/exams/{exam_id}/submit", summary="Enviar evaluación")
async def rendir(application_id: str, exam_id: str, request: Request, db: Session = Depends(get_db),
                 user: UsuarioSesion = Depends(require_user)):
    data = await read_json(request)
    submission = await run_in_threadpool(PostulacionService.submit_exam, db, application_id, exam_id, user, data)
    return JSONResponse(status_code=201, content={"submission": submission})


@router.get("/applications/{application_id}/psychometrics",
            summary="Resultados de Mini-IPIP y juicio situacional (solo RR. HH.)")
def pruebas_psicometricas(application_id: str, db: Session = Depends(get_db),
                          user: UsuarioSesion = Depends(require_staff)):
    return {"results": PostulacionService.psychometric_results(db, application_id)}


@router.patch("/submissions/{submission_id}/grade", summary="Calificar evaluación (preguntas abiertas)")
async def calificar(submission_id: str, request: Request, db: Session = Depends(get_db),
                    user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request)
    scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    return {"submission": await run_in_threadpool(PostulacionService.grade_submission, db, submission_id, scores, user)}
