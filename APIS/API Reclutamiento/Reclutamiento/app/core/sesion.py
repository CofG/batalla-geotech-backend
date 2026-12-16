"""Sesión de Reclutamiento a partir del JWT de Batalla (el que emite Gestión de Usuarios).

Reclutamiento no firma tokens propios. En cada petición valida el JWT con Gestión de
Usuarios (/mis-permisos y /yo) y toma el rol que el usuario tiene en el sistema RECLUTAMIENTO:
  "Administrador" -> "admin"      (reclutador / RR. HH.)
  "Candidato"     -> "candidate"
Si el usuario no tiene rol en RECLUTAMIENTO, para esta API no hay sesión.

Para no llamar a Gestión de Usuarios en cada clic, la validación se reutiliza durante
SESION_CACHE_SEGUNDOS. Por eso un usuario desactivado o con rol cambiado puede tardar
ese tiempo en notarlo.
"""
import hashlib
import threading
import time
from dataclasses import dataclass, field

from Reclutamiento.app.core.config import ROL_ADMINISTRADOR, ROL_CANDIDATO, SESION_CACHE_SEGUNDOS
from Reclutamiento.app.services import gestion_usuarios_client as gu

ROLES = {ROL_ADMINISTRADOR: "admin", ROL_CANDIDATO: "candidate"}


@dataclass(frozen=True)
class UsuarioSesion:
    id: int                 # dbo.usuarios.usuario_id
    username: str
    email: str
    full_name: str
    role: str               # "admin" | "candidate"
    created_at: str
    token: str = field(repr=False)


_candado = threading.Lock()
_cache: dict[str, tuple[float, UsuarioSesion | None]] = {}


def _clave(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def resolver(token: str, fresco: bool = False) -> UsuarioSesion | None:
    """Usuario dueño del token, o None si el token no vale, está inactivo o no tiene acceso a RECLUTAMIENTO.

    fresco=True ignora la caché (al iniciar sesión, para tomar siempre el rol actual).
    """
    clave, ahora = _clave(token), time.time()
    with _candado:
        guardado = _cache.get(clave)
        if guardado and guardado[0] > ahora and not fresco:
            return guardado[1]

    sesion = None
    permisos = gu.mis_permisos(token)
    rol = ROLES.get(gu.rol_en_reclutamiento(permisos) or "") if permisos else None
    if rol:
        datos = gu.yo(token)
        if datos:
            sesion = UsuarioSesion(
                id=int(datos["usuario_id"]), username=datos["username"], email=datos["email"],
                full_name=datos["nombre"], role=rol, created_at=str(datos.get("created_at") or ""), token=token,
            )

    with _candado:
        if len(_cache) > 5000:  # limpieza simple
            for k in [k for k, (vence, _) in _cache.items() if vence <= ahora]:
                _cache.pop(k, None)
        _cache[clave] = (ahora + SESION_CACHE_SEGUNDOS, sesion)
    return sesion


def olvidar(token: str) -> None:
    """Quita el token de la caché (al cerrar sesión o cambiar datos del usuario)."""
    with _candado:
        _cache.pop(_clave(token), None)
