"""Login del personal (RR. HH. / admin) con la API corporativa de Gestión de Usuarios.

Opcional: solo funciona si el .env define GESTION_USUARIOS_URL (p. ej. http://127.0.0.1:8003).
Sin esa variable el login es exactamente el de siempre. Los postulantes no cambian.

Flujo (el frontend no cambia, usa el mismo formulario de correo y contraseña):
1. Si el login local falla con 401, se consulta Gestión de Usuarios:
   POST /api/autenticacion/iniciar-sesion  y  GET /api/autenticacion/mis-permisos
2. Si la persona tiene el sistema RECLUTAMIENTO, entra como personal:
   rol "Administrador" -> admin; cualquier otro rol del sistema -> company (Empresa / TI).
3. Se crea o actualiza su usuario local (sin contraseña local) y recibe la sesión normal del portal.
No se modifica nada en Gestión de Usuarios: solo se leen sus respuestas.
"""
import logging
import uuid

import requests
from sqlalchemy.orm import Session

from Reclutamiento.app.core import config
from Reclutamiento.app.core.errors import AppError
from Reclutamiento.app.repositories.auth_repository import AuthRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion

log = logging.getLogger("reclutamiento")
PROVIDER = "gestion_usuarios"
NO_ACCESS = "Tu usuario no tiene acceso al sistema de Reclutamiento. Solicítalo al administrador."
DISABLED = "Tu cuenta está deshabilitada. Contacta al administrador."


def is_enabled() -> bool:
    return bool(config.env("GESTION_USUARIOS_URL"))


def _base_url() -> str:
    return (config.env("GESTION_USUARIOS_URL") or "").rstrip("/")


def _system_code() -> str:
    return (config.env("GESTION_USUARIOS_SISTEMA") or "RECLUTAMIENTO").strip().upper()


def _admin_role() -> str:
    return (config.env("GESTION_USUARIOS_ROL_ADMIN") or "Administrador").strip().lower()


def _remote_login(identifier: str, password: str) -> tuple[dict, dict] | None:
    """(usuario, permisos) de Gestión de Usuarios, o None si las credenciales no son válidas.
    Lanza ConnectionError si la API no responde."""
    timeout = float(config.env("GESTION_USUARIOS_TIMEOUT") or 8)
    try:
        r = requests.post(f"{_base_url()}/api/autenticacion/iniciar-sesion",
                          json={"identificador": identifier, "password": password}, timeout=timeout)
        if r.status_code in (401, 403, 422):
            return None
        r.raise_for_status()
        data = r.json()
        token = data.get("access_token")
        if not token:
            return None
        p = requests.get(f"{_base_url()}/api/autenticacion/mis-permisos",
                         headers={"Authorization": f"Bearer {token}"}, timeout=timeout)
        p.raise_for_status()
        return data.get("user") or {}, p.json()
    except (requests.RequestException, ValueError) as exc:
        raise ConnectionError(str(exc)) from exc


def staff_login(db: Session, email: str, password: str) -> UsuarioSesion | None:
    """Intenta el login del personal. None = no es personal de Gestión de Usuarios
    (o la API no responde): el login sigue con el mensaje de siempre."""
    if not is_enabled():
        return None
    try:
        result = _remote_login(email, password)
    except ConnectionError as exc:
        log.error("[gestion-usuarios] No responde %s: %s", _base_url(), exc)
        return None
    if result is None:
        return None
    remote_user, perms = result
    system = next((s for s in perms.get("sistemas") or []
                   if str(s.get("codigo", "")).upper() == _system_code()), None)
    if not system:
        raise AppError(403, NO_ACCESS)
    role_name = str((system.get("rol") or {}).get("nombre", "")).strip().lower()
    role = "admin" if role_name == _admin_role() else "company"

    remote_email = str(remote_user.get("email") or email).strip().lower()
    name = str(remote_user.get("nombre") or remote_user.get("username") or remote_email.split("@")[0])[:120]
    try:
        user = AuthRepository.get_by_email(db, remote_email)
        if user:
            if user.status == "inactive":
                raise AppError(403, DISABLED)
            changes = {}
            if user.role != role:
                changes["role"] = role
            if user.full_name != name:
                changes["full_name"] = name
            if changes:
                user = AuthRepository.update_user(db, user, **changes)
        else:
            user = AuthRepository.create_user(db, id=str(uuid.uuid4()), email=remote_email, password_hash=None,
                                              full_name=name, role=role, status="active", auth_provider=PROVIDER)
        return UsuarioSesion.from_model(user)
    except Exception:
        db.rollback()
        raise


__all__ = ["is_enabled", "staff_login"]
