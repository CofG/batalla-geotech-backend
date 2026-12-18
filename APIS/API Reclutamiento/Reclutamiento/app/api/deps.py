# Dependencias de sesión y permisos para las rutas.
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from Reclutamiento.app.core import sesion
from Reclutamiento.app.core.config import SESSION_COOKIE_NAME
from Reclutamiento.app.core.sesion import UsuarioSesion

esquema_bearer = HTTPBearer(auto_error=False)


def token_de(request: Request, credenciales: HTTPAuthorizationCredentials | None) -> str | None:
    """Token del header o de la cookie."""
    return credenciales.credentials if credenciales else request.cookies.get(SESSION_COOKIE_NAME)


# Usuario si hay sesión, si no None
def usuario_opcional(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
) -> UsuarioSesion | None:
    token = token_de(request, credenciales)
    if not token:
        return None
    # Protección CSRF para sesiones por cookie
    if not credenciales and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-requested-with") not in ("fetch", "XMLHttpRequest"):
            raise HTTPException(403, "Solicitud rechazada por verificación de origen.")
    return sesion.resolver(token)


# Exige sesión iniciada
def usuario_actual(usuario: UsuarioSesion | None = Depends(usuario_opcional)) -> UsuarioSesion:
    if not usuario:
        raise HTTPException(401, "Debes iniciar sesión para continuar.")
    return usuario


# Exige rol Administrador
def requiere_staff(usuario: UsuarioSesion = Depends(usuario_actual)) -> UsuarioSesion:
    if usuario.role != "admin":
        raise HTTPException(403, "No tienes permisos para acceder a este recurso de Empresa / TI.")
    return usuario
