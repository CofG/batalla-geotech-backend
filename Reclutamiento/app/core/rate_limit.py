"""Límite de solicitudes por IP, en memoria (mismos límites y mensajes que Node)."""
import threading
import time
from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse

from Reclutamiento.app.core.http import client_ip


@dataclass
class _Entry:
    count: int
    reset_at: float


class RateLimiter:
    def __init__(self, window_minutes: int, limit: int, message: str, skip_successful: bool = False):
        self.window = window_minutes * 60
        self.limit = limit
        self.message = message
        self.skip_successful = skip_successful
        self._hits: dict[str, _Entry] = {}
        self._lock = threading.Lock()

    def _entry(self, key: str) -> _Entry:
        now = time.time()
        entry = self._hits.get(key)
        if entry is None or entry.reset_at <= now:
            entry = _Entry(0, now + self.window)
            self._hits[key] = entry
            if len(self._hits) > 10_000:  # limpieza simple
                for k in [k for k, e in self._hits.items() if e.reset_at <= now]:
                    self._hits.pop(k, None)
        return entry

    def check(self, request: Request) -> tuple[JSONResponse | None, _Entry]:
        """Devuelve una respuesta 429 si se pasó el límite; si no, cuenta la solicitud."""
        with self._lock:
            entry = self._entry(client_ip(request))
            seconds_left = max(1, int(entry.reset_at - time.time()))
            if entry.count >= self.limit:
                resp = JSONResponse(status_code=429, content={"error": self.message})
                resp.headers["Retry-After"] = str(seconds_left)
                return resp, entry
            entry.count += 1
            return None, entry

    def done(self, entry: _Entry, status_code: int) -> None:
        """Los intentos exitosos no cuentan (solo si skip_successful)."""
        if self.skip_successful and status_code < 400:
            with self._lock:
                entry.count = max(0, entry.count - 1)


login_limiter = RateLimiter(
    15, 10, "Demasiados intentos de inicio de sesión. Espera 15 minutos e intenta nuevamente.", True)
register_limiter = RateLimiter(
    60, 10, "Se alcanzó el límite de registros desde esta conexión. Intenta más tarde.")
forgot_password_limiter = RateLimiter(
    15, 5, "Demasiadas solicitudes de recuperación. Espera 15 minutos.")
reset_password_limiter = RateLimiter(
    15, 10, "Demasiados intentos. Espera 15 minutos e intenta nuevamente.")
