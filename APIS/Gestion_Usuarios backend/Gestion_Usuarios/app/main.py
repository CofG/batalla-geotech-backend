from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from Gestion_Usuarios.app.api.routes.autenticacion import router as autenticacion_router
from Gestion_Usuarios.app.api.routes.asignaciones import router as asignaciones_router
from Gestion_Usuarios.app.api.routes.modulos import router as modulos_router
from Gestion_Usuarios.app.api.routes.permisos import router as permisos_router
from Gestion_Usuarios.app.api.routes.roles import router as roles_router
from Gestion_Usuarios.app.api.routes.sistemas import router as sistemas_router
from Gestion_Usuarios.app.api.routes.usuarios import router as usuarios_router
from Gestion_Usuarios.app.core.config import AUTO_CREATE_TABLES
from Gestion_Usuarios.app.core.database import Base, engine
from Gestion_Usuarios.app.models import Modulo, Permiso, Rol, RolPermiso, Sistema, Usuario, UsuarioRolSistema  # noqa: F401

if AUTO_CREATE_TABLES:
    Base.metadata.create_all(bind=engine)

app = FastAPI(title="API Gestión de Usuarios y Roles", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Reemplazar por dominios concretos en producción.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Sistema"])
def inicio():
    return {"mensaje": "API de gestión de usuarios funcionando correctamente", "version": "1.0.0"}


app.include_router(autenticacion_router)
app.include_router(usuarios_router)
app.include_router(asignaciones_router)
app.include_router(sistemas_router)
app.include_router(roles_router)
app.include_router(modulos_router)
app.include_router(permisos_router)
