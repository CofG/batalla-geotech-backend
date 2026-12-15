"""Rutas de usuarios (panel admin) y de la cuenta propia (mismas URL y respuestas que Node)."""
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import (
    enforce_csrf_for_cookies,
    get_db,
    optional_user,
    require_admin,
    require_staff,
    require_user,
)
from Reclutamiento.app.core.http import client_ip, read_json
from Reclutamiento.app.core.rate_limit import reset_password_limiter
from Reclutamiento.app.core.security import SESSION_COOKIE_NAME
from Reclutamiento.app.repositories.audit_repository import AuditRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services.auth_service import AuthService
from Reclutamiento.app.services.usuario_service import UsuarioService

usuarios_router = APIRouter(prefix="/api/users", tags=["Usuarios"], dependencies=[Depends(enforce_csrf_for_cookies)])
cuenta_router = APIRouter(prefix="/api/account", tags=["Cuenta"])

_COOKIE = dict(key=SESSION_COOKIE_NAME, httponly=True, secure=True, samesite="none", partitioned=True, path="/")


def _query_text(request: Request, key: str) -> str | None:
    values = request.query_params.getlist(key)
    return values[0] if len(values) == 1 else None  # Node ignora ?x=a&x=b (llega como lista)


@usuarios_router.get("", summary="Listar usuarios (Empresa / TI)")
def listar(request: Request, db: Session = Depends(get_db), _user: UsuarioSesion = Depends(require_staff)):
    search = _query_text(request, "search")
    return {"users": UsuarioService.list_users(db, search[:120] if search else None,
                                               _query_text(request, "role"), _query_text(request, "status"))}


@usuarios_router.patch("/{user_id}/status", summary="Activar o desactivar cuenta (solo admin)")
async def cambiar_estado(user_id: str, request: Request, db: Session = Depends(get_db),
                         actor: UsuarioSesion = Depends(require_admin)):
    data = await read_json(request)
    user_id = user_id.strip()
    updated = await run_in_threadpool(UsuarioService.update_status, db, user_id, data.get("status"), actor)
    AuditRepository.record("user.status_changed", "user", user_id, {"id": actor.id, "email": actor.email},
                           {"status": updated["status"], "email": updated["email"]}, client_ip(request))
    return {"user": updated}


@usuarios_router.patch("/{user_id}/role", summary="Cambiar rol (solo admin)")
async def cambiar_rol(user_id: str, request: Request, db: Session = Depends(get_db),
                      actor: UsuarioSesion = Depends(require_admin)):
    data = await read_json(request)
    user_id = user_id.strip()
    updated = await run_in_threadpool(UsuarioService.update_role, db, user_id, data.get("role"), actor)
    AuditRepository.record("user.role_changed", "user", user_id, {"id": actor.id, "email": actor.email},
                           {"role": updated["role"], "email": updated["email"]}, client_ip(request))
    return {"user": updated}


@cuenta_router.get("/export", summary="Descargar mis datos")
def exportar(db: Session = Depends(get_db), user: UsuarioSesion = Depends(require_user)):
    profile = AuthService.get_profile(db, user.id)
    return JSONResponse(content=UsuarioService.export_own_data(db, user, profile),
                        headers={"Content-Disposition": 'attachment; filename="mis-datos.json"'})


@cuenta_router.delete("", summary="Eliminar mi cuenta (postulantes)")
async def eliminar_cuenta(request: Request, db: Session = Depends(get_db)):
    blocked, entry = reset_password_limiter.check(request)
    if blocked:
        return blocked
    status = 500
    try:
        enforce_csrf_for_cookies(request)
        user = await run_in_threadpool(optional_user, request, db)
        user = require_user(user)
        data = await read_json(request)
        await run_in_threadpool(UsuarioService.delete_own_account, db, user, data)
        AuditRepository.record("account.deleted_by_owner", "user", user.id, None, {"email": user.email},
                               client_ip(request))
        resp = JSONResponse(content={"ok": True})
        resp.delete_cookie(**_COOKIE)
        status = 200
        return resp
    except Exception as exc:
        status = getattr(exc, "status_code", 500)
        raise
    finally:
        reset_password_limiter.done(entry, status)
