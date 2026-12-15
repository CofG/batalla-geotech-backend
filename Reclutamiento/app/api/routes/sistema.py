from fastapi import APIRouter
from fastapi.responses import JSONResponse

from Reclutamiento.app.services.sistema_service import SistemaService

router = APIRouter(prefix="/api", tags=["Sistema"])


@router.get("/health", summary="Estado de la API y de la base de datos")
def salud():
    estado = SistemaService.estado()
    # Misma respuesta que el backend Node: 200 si la base responde, 503 si no.
    return JSONResponse(status_code=200 if estado["database"] == "ok" else 503, content=estado)
