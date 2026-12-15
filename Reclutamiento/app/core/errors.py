"""Errores de la API con el mismo formato que el backend Node: {"error": "mensaje"}."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("reclutamiento")


class AppError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def handle_db_error(context: str, exc: Exception, fallback: str) -> AppError:
    """Deja pasar los AppError; cualquier otro error se registra y se oculta al usuario."""
    if isinstance(exc, AppError):
        return exc
    log.exception("[db:%s] %s", context, exc)
    return AppError(500, fallback)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_req: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message})

    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, _exc: RequestValidationError):
        return JSONResponse(status_code=400, content={"error": "El formato de la solicitud no es válido."})

    @app.exception_handler(StarletteHTTPException)
    async def _http(_req: Request, exc: StarletteHTTPException):
        if exc.status_code in (404, 405):
            return JSONResponse(status_code=404, content={"error": "Endpoint no encontrado."})
        return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})

    @app.exception_handler(Exception)
    async def _unexpected(_req: Request, exc: Exception):
        log.exception("[api] Error no controlado: %s", exc)
        return JSONResponse(status_code=500, content={"error": "Error interno del servidor."})
