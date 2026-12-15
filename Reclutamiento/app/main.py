"""API de Reclutamiento en FastAPI.

Correr desde la carpeta backend:
    python -m uvicorn Reclutamiento.app.main:app --port 8000

En desarrollo la inicia sola el servidor Node (backend/fastapi.ts), que además
reenvía a esta API las rutas /api que ya están migradas.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from Reclutamiento.app.api.routes.autenticacion import router as autenticacion_router
from Reclutamiento.app.api.routes.convocatorias import router as convocatorias_router
from Reclutamiento.app.api.routes.plantillas import router as plantillas_router
from Reclutamiento.app.api.routes.postulaciones import router as postulaciones_router
from Reclutamiento.app.api.routes.sistema import router as sistema_router
from Reclutamiento.app.api.routes.usuarios import cuenta_router, usuarios_router
from Reclutamiento.app.core.errors import register_error_handlers
from Reclutamiento.app.core.database import SessionLocal
from Reclutamiento.app.core.migrations import run_migrations
from Reclutamiento.app.services import pruebas_estandar

logging.basicConfig(level=logging.INFO, format="[fastapi] %(message)s")
log = logging.getLogger("reclutamiento")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Crea las tablas que falten (mismos scripts SQL que usa Node). Si la base no
    # responde, la API arranca igual y /api/health lo informa.
    try:
        run_migrations()
        log.info("SQL Server listo.")
    except Exception as exc:
        log.error("No se pudo preparar SQL Server: %s", exc)
    # Mini-IPIP y juicio situacional en todas las convocatorias (también las creadas por Node).
    try:
        with SessionLocal() as db:
            completadas = pruebas_estandar.asegurar_todas(db)
        if completadas:
            log.info("Pruebas estándar agregadas a %s convocatoria(s).", completadas)
    except Exception as exc:
        log.error("No se pudieron agregar las pruebas estándar: %s", exc)
    yield


app = FastAPI(
    title="API de Reclutamiento - BATALLA GEOTECH",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/", tags=["Sistema"], summary="Comprobar que la API está activa")
def inicio():
    return {"mensaje": "API de Reclutamiento funcionando", "version": app.version}


register_error_handlers(app)


@app.middleware("http")
async def utf8_charset(request, call_next):
    """Igual que Node: 'application/json; charset=utf-8' (algunos clientes asumen Latin-1 si falta)."""
    response = await call_next(request)
    if response.headers.get("content-type") == "application/json":
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response


app.include_router(sistema_router)
app.include_router(autenticacion_router)
app.include_router(convocatorias_router)
app.include_router(plantillas_router)
app.include_router(postulaciones_router)
app.include_router(usuarios_router)
app.include_router(cuenta_router)
