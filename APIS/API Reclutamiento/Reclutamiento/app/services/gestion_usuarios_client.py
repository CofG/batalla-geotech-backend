# Llamadas a la API de Gestión de Usuarios.
import threading
import time
from dataclasses import dataclass

import httpx
from fastapi import HTTPException

from Reclutamiento.app.core.config import (
    ROL_ADMINISTRADOR, ROL_CANDIDATO, SISTEMA_CODIGO,
    USUARIOS_API_SERVICIO_PASSWORD, USUARIOS_API_SERVICIO_USUARIO, USUARIOS_API_URL,
)

TIMEOUT = 10
SIN_CONEXION = "No se pudo conectar con el sistema de Gestión de Usuarios."
ERROR_REMOTO = "El sistema de Gestión de Usuarios respondió con un error."


# Petición base
def _peticion(metodo: str, ruta: str, token: str | None = None, **kwargs) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return httpx.request(metodo, f"{USUARIOS_API_URL}{ruta}", headers=headers, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError:
        raise HTTPException(503, SIN_CONEXION)


def _json_o_error(resp: httpx.Response, esperado: int = 200):
    if resp.status_code != esperado:
        print(f"[gestion_usuarios] {resp.request.method} {resp.request.url.path} -> {resp.status_code}: {resp.text[:300]}")
        raise HTTPException(502, ERROR_REMOTO)
    return resp.json()


# ---------- Con el token del usuario ----------

def iniciar_sesion(identificador: str, password: str) -> dict | None:
    """None si las credenciales no son válidas."""
    resp = _peticion("POST", "/api/autenticacion/iniciar-sesion",
                     json={"identificador": identificador, "password": password})
    if resp.status_code in (401, 422):
        return None
    return _json_o_error(resp)


def yo(token: str) -> dict | None:
    """Datos del usuario o None."""
    resp = _peticion("GET", "/api/autenticacion/yo", token)
    if resp.status_code == 401:
        return None
    return _json_o_error(resp)


def mis_permisos(token: str) -> dict | None:
    """Sistemas y roles del usuario o None."""
    resp = _peticion("GET", "/api/autenticacion/mis-permisos", token)
    if resp.status_code == 401:
        return None
    return _json_o_error(resp)


def rol_en_reclutamiento(permisos: dict) -> str | None:
    """Rol en RECLUTAMIENTO o None."""
    for sistema in permisos.get("sistemas", []):
        if (sistema.get("codigo") or "").upper() == SISTEMA_CODIGO.upper():
            return (sistema.get("rol") or {}).get("nombre")
    return None


# ---------- Cuenta de servicio ----------

_candado = threading.Lock()
_token_servicio: dict = {"token": None, "vence": 0.0}


def _obtener_token_servicio(renovar: bool = False) -> str:
    with _candado:
        if renovar or not _token_servicio["token"] or time.time() >= _token_servicio["vence"]:
            datos = iniciar_sesion(USUARIOS_API_SERVICIO_USUARIO, USUARIOS_API_SERVICIO_PASSWORD)
            if not datos:
                print("[gestion_usuarios] La cuenta de servicio no pudo iniciar sesión: revise USUARIOS_API_SERVICIO_* en .env")
                raise HTTPException(503, "El registro no está disponible por el momento. Inténtalo más tarde.")
            _token_servicio["token"] = datos["access_token"]
            # Se renueva antes de vencer
            _token_servicio["vence"] = time.time() + max(int(datos.get("expires_in", 300)) - 60, 30)
        return _token_servicio["token"]


def _servicio(metodo: str, ruta: str, **kwargs) -> httpx.Response:
    """Petición con la cuenta de servicio."""
    resp = _peticion(metodo, ruta, _obtener_token_servicio(), **kwargs)
    if resp.status_code == 401:
        resp = _peticion(metodo, ruta, _obtener_token_servicio(renovar=True), **kwargs)
    if resp.status_code == 403:
        print(f"[gestion_usuarios] La cuenta de servicio no tiene permiso para {metodo} {ruta}: {resp.text[:200]}")
        raise HTTPException(503, "Falta un permiso a la cuenta de servicio de Reclutamiento en Gestión de Usuarios.")
    return resp


@dataclass(frozen=True)
class IdsReclutamiento:
    sistema_id: int
    rol_administrador: int
    rol_candidato: int


_ids_cache: dict = {}


def ids_reclutamiento() -> IdsReclutamiento:
    """Ids del sistema y sus roles (se guardan en memoria)."""
    if "ids" not in _ids_cache:
        sistemas = _json_o_error(_servicio("GET", "/api/sistemas"))
        sistema = next((s for s in sistemas if s["codigo"].upper() == SISTEMA_CODIGO.upper() and s["activo"]), None)
        roles = _json_o_error(_servicio("GET", "/api/roles")) if sistema else []
        por_nombre = {r["nombre"]: r["rol_id"] for r in roles if r["sistema_id"] == (sistema or {}).get("sistema_id") and r["activo"]}
        if not sistema or ROL_ADMINISTRADOR not in por_nombre or ROL_CANDIDATO not in por_nombre:
            print(f"[gestion_usuarios] Falta el sistema {SISTEMA_CODIGO} o sus roles "
                  f"'{ROL_ADMINISTRADOR}'/'{ROL_CANDIDATO}' en Gestión de Usuarios.")
            raise HTTPException(503, "El sistema de Reclutamiento aún no está registrado en Gestión de Usuarios.")
        _ids_cache["ids"] = IdsReclutamiento(sistema["sistema_id"], por_nombre[ROL_ADMINISTRADOR], por_nombre[ROL_CANDIDATO])
    return _ids_cache["ids"]


def listar_usuarios() -> list[dict]:
    return _json_o_error(_servicio("GET", "/api/usuarios"))


def obtener_usuario(usuario_id: int) -> dict | None:
    resp = _servicio("GET", f"/api/usuarios/{usuario_id}")
    if resp.status_code == 404:
        return None
    return _json_o_error(resp)


def buscar_por_email(email: str) -> dict | None:
    email = email.strip().lower()
    return next((u for u in listar_usuarios() if (u.get("email") or "").lower() == email), None)


def crear_usuario(username: str, nombre: str, email: str, password: str) -> dict:
    resp = _servicio("POST", "/api/usuarios",
                     json={"username": username, "nombre": nombre, "email": email, "password": password, "activo": True})
    if resp.status_code == 422:
        raise HTTPException(400, "Revisa los datos ingresados: nombre (mín. 2 caracteres) y contraseña (mín. 8 caracteres).")
    return _json_o_error(resp, 201)


def actualizar_usuario(usuario_id: int, **campos) -> dict:
    resp = _servicio("PUT", f"/api/usuarios/{usuario_id}", json=campos)
    if resp.status_code == 404:
        raise HTTPException(404, "Usuario no encontrado.")
    return _json_o_error(resp)


def listar_asignaciones(usuario_id: int | None = None) -> list[dict]:
    """Roles de los usuarios por sistema."""
    params = {"usuario_id": usuario_id} if usuario_id else None
    return _json_o_error(_servicio("GET", "/api/asignaciones/usuarios", params=params))


def asignar_rol(usuario_id: int, rol_id: int) -> dict:
    """Asigna o cambia el rol en RECLUTAMIENTO."""
    resp = _servicio("POST", "/api/asignaciones/usuarios",
                     json={"usuario_id": usuario_id, "sistema_id": ids_reclutamiento().sistema_id, "rol_id": rol_id})
    return _json_o_error(resp, 201)


def rol_id_en_reclutamiento(usuario_id: int) -> int | None:
    sistema_id = ids_reclutamiento().sistema_id
    return next((a["rol_id"] for a in listar_asignaciones(usuario_id) if a["sistema_id"] == sistema_id), None)
