"""Rutas de autenticación y perfil (mismas URL y respuestas que backend/routes/authRoutes.ts)."""
from collections.abc import Callable

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import enforce_csrf_for_cookies, get_db, optional_user, require_user
from Reclutamiento.app.core.http import client_ip, read_json, text
from Reclutamiento.app.core.rate_limit import (
    RateLimiter,
    forgot_password_limiter,
    login_limiter,
    register_limiter,
    reset_password_limiter,
)
from Reclutamiento.app.core.security import SESSION_COOKIE_NAME, TOKEN_TTL_SECONDS, sign_session_token
from Reclutamiento.app.repositories.audit_repository import AuditRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services.auth_service import AuthService

router = APIRouter(prefix="/api", tags=["Autenticación"])

_COOKIE = dict(key=SESSION_COOKIE_NAME, httponly=True, secure=True, samesite="none", partitioned=True, path="/")


def _with_session(user: UsuarioSesion, status: int = 200) -> JSONResponse:
    token = sign_session_token(user.id, user.role, user.email, user.token_version)
    resp = JSONResponse(status_code=status, content={"user": user.salida(), "token": token})
    resp.set_cookie(value=token, max_age=TOKEN_TTL_SECONDS, **_COOKIE)
    return resp


def _clear_cookie(resp: JSONResponse) -> JSONResponse:
    resp.delete_cookie(**_COOKIE)
    return resp


async def _limited(request: Request, limiter: RateLimiter, handler: Callable) -> JSONResponse:
    """Aplica un límite de intentos alrededor de la ruta."""
    blocked, entry = limiter.check(request)
    if blocked:
        return blocked
    try:
        resp = await handler()
    except Exception as exc:
        limiter.done(entry, getattr(exc, "status_code", 500))
        raise
    limiter.done(entry, resp.status_code)
    return resp


@router.get("/auth/config", summary="¿Existe ya una cuenta de Empresa / TI?")
def config_auth(db: Session = Depends(get_db)):
    return {"companyConfigured": AuthService.has_staff_account(db)}


@router.post("/auth/register", summary="Registro de postulante")
async def registrar(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        user = await run_in_threadpool(AuthService.register_candidate, db, text(data, "email"), text(data, "password"), text(data, "fullName"))
        return _with_session(user, 201)
    return await _limited(request, register_limiter, h)


@router.post("/auth/login", summary="Inicio de sesión con correo y contraseña")
async def login(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        return _with_session(await run_in_threadpool(AuthService.login_with_password, db, text(data, "email"), text(data, "password")))
    return await _limited(request, login_limiter, h)


@router.post("/auth/firebase", summary="Inicio de sesión con Google")
async def login_google(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        return _with_session(await run_in_threadpool(AuthService.login_with_firebase, db, data.get("idToken")))
    return await _limited(request, login_limiter, h)


@router.post("/auth/setup-admin", summary="Crear la primera cuenta administradora")
async def setup_admin(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        user = await run_in_threadpool(AuthService.setup_initial_admin, db, text(data, "email"), text(data, "password"), text(data, "fullName"))
        await run_in_threadpool(AuditRepository.record, "auth.initial_admin_created", "user", user.id,
                               actor={"id": user.id, "email": user.email}, ip_address=client_ip(request))
        return _with_session(user, 201)
    return await _limited(request, register_limiter, h)


@router.post("/auth/logout", summary="Cerrar sesión (invalida el token)",
             dependencies=[Depends(enforce_csrf_for_cookies)])
def logout(user: UsuarioSesion | None = Depends(optional_user), db: Session = Depends(get_db)):
    if user:
        try:
            AuthService.logout_everywhere(db, user)
        except Exception:
            pass  # igual se borra la cookie
    return _clear_cookie(JSONResponse({"ok": True}))


@router.post("/auth/forgot-password", summary="Solicitar recuperación de contraseña")
async def olvide_contrasena(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        return JSONResponse(await run_in_threadpool(AuthService.request_password_reset, db, text(data, "email")))
    return await _limited(request, forgot_password_limiter, h)


@router.post("/auth/reset-password", summary="Restablecer contraseña con el código recibido")
async def restablecer_contrasena(request: Request, db: Session = Depends(get_db)):
    async def h():
        data = await read_json(request)
        result = await run_in_threadpool(AuthService.reset_password, db, text(data, "token"), text(data, "newPassword"))
        return _clear_cookie(JSONResponse(result))
    return await _limited(request, reset_password_limiter, h)


@router.get("/auth/me", summary="Usuario de la sesión actual")
def yo(user: UsuarioSesion | None = Depends(optional_user), db: Session = Depends(get_db)):
    if not user:
        return {"user": None, "profile": None}
    profile = AuthService.get_profile(db, user.id) if user.role == "candidate" else None
    return {"user": user.salida(), "profile": profile}


@router.post("/auth/change-password", summary="Cambiar mi contraseña")
async def cambiar_contrasena(request: Request, db: Session = Depends(get_db)):
    async def h():
        enforce_csrf_for_cookies(request)
        user = await run_in_threadpool(optional_user, request, db)
        if not user:
            return JSONResponse(status_code=401, content={"error": "Debes iniciar sesión para continuar."})
        data = await read_json(request)
        updated = await run_in_threadpool(AuthService.change_password, db, user, text(data, "currentPassword"), text(data, "newPassword"))
        await run_in_threadpool(AuditRepository.record, "auth.password_changed", "user", user.id,
                               actor={"id": user.id, "email": user.email}, ip_address=client_ip(request))
        # Sesión nueva: las demás sesiones abiertas quedan cerradas.
        return _with_session(updated)
    return await _limited(request, reset_password_limiter, h)


@router.get("/profile", summary="Mi perfil de postulante")
def ver_perfil(user: UsuarioSesion = Depends(require_user), db: Session = Depends(get_db)):
    return {"profile": AuthService.get_profile(db, user.id)}


@router.put("/profile", summary="Guardar mi perfil de postulante",
            dependencies=[Depends(enforce_csrf_for_cookies)])
async def guardar_perfil(request: Request, user: UsuarioSesion = Depends(require_user),
                         db: Session = Depends(get_db)):
    data = await read_json(request)
    return {"profile": await run_in_threadpool(AuthService.save_profile, db, user, data)}
