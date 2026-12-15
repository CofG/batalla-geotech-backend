"""Dependencias comunes: base de datos y sesión del usuario (equivale a backend/middlewares/auth.ts)."""
import logging

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.errors import AppError
from Reclutamiento.app.core.firebase import verify_id_token
from Reclutamiento.app.core.security import SESSION_COOKIE_NAME, verify_session_token
from Reclutamiento.app.repositories.auth_repository import AuthRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion

log = logging.getLogger("reclutamiento")


def _resolve_token(db: Session, token: str) -> UsuarioSesion | None:
    parts = token.split(".")
    if len(parts) == 2:  # sesión propia firmada con HMAC
        payload = verify_session_token(token)
        if not payload:
            return None
        user = AuthRepository.get_by_id(db, payload["userId"])
        if not user or user.status == "inactive":
            return None
        if (payload.get("tokenVersion") or 0) != (user.token_version or 0):
            return None
        return UsuarioSesion.from_model(user)
    if len(parts) == 3:  # token de Google (Firebase)
        try:
            decoded = verify_id_token(token)
        except Exception:
            return None
        user = AuthRepository.get_by_uid(db, decoded["uid"])
        if not user or user.status == "inactive":
            return None
        return UsuarioSesion.from_model(user)
    return None


def optional_user(request: Request, db: Session = Depends(get_db)) -> UsuarioSesion | None:
    try:
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
            request.state.auth_via_cookie = False
            return _resolve_token(db, token) if token else None
        cookie = request.cookies.get(SESSION_COOKIE_NAME)
        if cookie:
            user = _resolve_token(db, cookie)
            request.state.auth_via_cookie = bool(user)
            return user
    except Exception as exc:
        log.error("[auth] No se pudo resolver la sesión: %s", exc)
    return None


def require_user(user: UsuarioSesion | None = Depends(optional_user)) -> UsuarioSesion:
    if not user:
        raise AppError(401, "Debes iniciar sesión para continuar.")
    return user


def require_staff(user: UsuarioSesion = Depends(require_user)) -> UsuarioSesion:
    if user.role not in ("company", "admin"):
        raise AppError(403, "No tienes permisos para acceder a este recurso de Empresa / TI.")
    return user


def require_admin(user: UsuarioSesion = Depends(require_user)) -> UsuarioSesion:
    if user.role != "admin":
        raise AppError(403, "Solo un administrador puede realizar esta acción.")
    return user


def enforce_csrf_for_cookies(request: Request) -> None:
    """Con sesión por cookie, exige la cabecera X-Requested-With (protección CSRF), igual que Node."""
    if request.method.upper() in ("GET", "HEAD", "OPTIONS"):
        return
    if request.headers.get("authorization", "").startswith("Bearer "):
        return
    if f"{SESSION_COOKIE_NAME}=" not in request.headers.get("cookie", ""):
        return
    if request.headers.get("x-requested-with") in ("fetch", "XMLHttpRequest"):
        return
    raise AppError(403, "Solicitud rechazada por verificación de origen.")


__all__ = ["get_db", "optional_user", "require_user", "require_staff", "require_admin", "enforce_csrf_for_cookies"]
