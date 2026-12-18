# Punto de entrada de la API.
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from Reclutamiento.app.api.routes.autenticacion import router as autenticacion_router
from Reclutamiento.app.api.routes.examenes import router as examenes_router
from Reclutamiento.app.api.routes.plantillas import router as plantillas_router
from Reclutamiento.app.api.routes.postulaciones import router as postulaciones_router
from Reclutamiento.app.api.routes.usuarios import router as usuarios_router
from Reclutamiento.app.api.routes.vacantes import router as vacantes_router
from Reclutamiento.app.core.config import AUTO_CREATE_TABLES, CORS_ORIGINS, MAX_BODY_MB
from Reclutamiento.app.core.migraciones import aplicar_migraciones

# Crea las tablas que falten al arrancar.
if AUTO_CREATE_TABLES:
    aplicar_migraciones()

app = FastAPI(
    title="API Reclutamiento y Selección",
    version="1.0.0",
    max_body_size=MAX_BODY_MB * 1024 * 1024,  # los archivos vienen dentro del JSON
)

# Páginas que pueden consumir la API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Todos los errores salen como {"error": "..."}.
@app.exception_handler(StarletteHTTPException)
def error_http(_: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
def error_validacion(_: Request, exc: RequestValidationError):
    return JSONResponse({"error": "Datos inválidos.", "detalles": exc.errors()}, status_code=422)


@app.exception_handler(Exception)
def error_interno(_: Request, exc: Exception):
    print(f"[error] {exc!r}")
    return JSONResponse({"error": "Error interno del servidor."}, status_code=500)


@app.get("/", tags=["Sistema"])
def inicio():
    return {"mensaje": "API de reclutamiento funcionando correctamente", "version": "1.0.0"}


# Rutas
app.include_router(autenticacion_router)
app.include_router(vacantes_router)
app.include_router(plantillas_router)
app.include_router(postulaciones_router)
app.include_router(examenes_router)
app.include_router(usuarios_router)
