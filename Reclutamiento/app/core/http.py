"""Utilidades HTTP comunes."""
import json
from datetime import datetime, timezone

from fastapi import Request

from Reclutamiento.app.core.errors import AppError

MAX_JSON_BYTES = 1 * 1024 * 1024  # 1 MB, igual que Node para estas rutas


async def read_json(request: Request, max_bytes: int = MAX_JSON_BYTES) -> dict:
    """Lee el cuerpo JSON como dict ({} si viene vacío). Mismos errores que Node."""
    body = await request.body()
    if len(body) > max_bytes:
        raise AppError(413, "El contenido enviado es demasiado grande.")
    if not body.strip():
        return {}
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise AppError(400, "El formato de la solicitud no es válido.")
    return data if isinstance(data, dict) else {}


def text(data: dict, key: str) -> str:
    """Valor de texto de un campo; cualquier otro tipo cuenta como vacío."""
    value = data.get(key)
    return value if isinstance(value, str) else ""


def client_ip(request: Request) -> str:
    """IP real del usuario. Solo se confía en X-Forwarded-For si viene del servidor Node local."""
    peer = request.client.host if request.client else ""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if peer in ("127.0.0.1", "::1") and forwarded:
        return forwarded
    return peer or "desconocido"


def iso(value: datetime | None) -> str | None:
    """Fecha en el mismo formato que Date.toISOString() de Node: 2026-12-14T10:00:00.000Z."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
