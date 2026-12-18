# Valida el token de Gestión de Usuarios y obtiene el rol en Reclutamiento.
import hashlib
import threading
import time
from dataclasses import dataclass, field

from Reclutamiento.app.core.config import ROL_ADMINISTRADOR, ROL_CANDIDATO, SESION_CACHE_SEGUNDOS
from Reclutamiento.app.services import gestion_usuarios_client as gu

# Rol en Gestión -> rol en la página
ROLES = {ROL_ADMINISTRADOR: "admin", ROL_CANDIDATO: "candidate"}


# Usuario con sesión iniciada
@dataclass(frozen=True)
class UsuarioSesion:
    id: int
    username: str
    email: str
    full_name: str
    role: str  # admin | candidate
    created_at: str
    token: str = field(repr=False)


# Caché corta para no consultar en cada petición
_candado = threading.Lock()
_cache: dict[str, tuple[float, UsuarioSesion | None]] = {}


def _clave(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def resolver(token: str, fresco: bool = False) -> UsuarioSesion | None:
    """Devuelve el usuario del token o None si no tiene acceso."""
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
        if len(_cache) > 5000:
            for k in [k for k, (vence, _) in _cache.items() if vence <= ahora]:
                _cache.pop(k, None)
        _cache[clave] = (ahora + SESION_CACHE_SEGUNDOS, sesion)
    return sesion


def olvidar(token: str) -> None:
    with _candado:
        _cache.pop(_clave(token), None)
