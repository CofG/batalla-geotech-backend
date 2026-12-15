"""Rutas de plantillas de convocatoria (mismas URL y respuestas que Node). Solo Empresa / TI."""
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import enforce_csrf_for_cookies, get_db, require_staff
from Reclutamiento.app.api.routes.convocatorias import MAX_VACANCY_BYTES
from Reclutamiento.app.core.http import read_json
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services.convocatoria_service import ConvocatoriaService

router = APIRouter(prefix="/api/templates", tags=["Plantillas"], dependencies=[Depends(enforce_csrf_for_cookies)])


@router.get("", summary="Listar plantillas")
def listar(db: Session = Depends(get_db), _user: UsuarioSesion = Depends(require_staff)):
    return {"templates": ConvocatoriaService.list_templates(db)}


@router.post("", summary="Crear plantilla")
async def crear(request: Request, db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request, MAX_VACANCY_BYTES)
    template = await run_in_threadpool(ConvocatoriaService.create_template, db, data, user)
    return JSONResponse(status_code=201, content={"template": template})


@router.put("/{template_id}", summary="Editar plantilla")
async def editar(template_id: str, request: Request, db: Session = Depends(get_db),
                 _user: UsuarioSesion = Depends(require_staff)):
    data = await read_json(request, MAX_VACANCY_BYTES)
    return {"template": await run_in_threadpool(ConvocatoriaService.update_template, db, template_id, data)}


@router.delete("/{template_id}", summary="Eliminar plantilla")
def eliminar(template_id: str, db: Session = Depends(get_db), _user: UsuarioSesion = Depends(require_staff)):
    ConvocatoriaService.delete_template(db, template_id)
    return {"ok": True}
