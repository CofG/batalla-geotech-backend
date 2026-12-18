# Configuración leída del .env.
import os
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value or not value.strip():
        raise RuntimeError(f"Configure {name} en {ENV_PATH}")
    return value


DATABASE_URL = required_env("RECLUTAMIENTO_DATABASE_URL")
# Esquema donde van nuestras tablas.
ESQUEMA_BD = "reclutamiento"
# API de Gestión de Usuarios.
USUARIOS_API_URL = required_env("USUARIOS_API_URL").rstrip("/")
# Cuenta de servicio para registrar candidatos y administrar usuarios.
USUARIOS_API_SERVICIO_USUARIO = required_env("USUARIOS_API_SERVICIO_USUARIO")
USUARIOS_API_SERVICIO_PASSWORD = required_env("USUARIOS_API_SERVICIO_PASSWORD")
# Sistema y roles en Gestión de Usuarios.
SISTEMA_CODIGO = os.getenv("SISTEMA_CODIGO", "RECLUTAMIENTO")
ROL_ADMINISTRADOR = os.getenv("ROL_ADMINISTRADOR", "Administrador")
ROL_CANDIDATO = os.getenv("ROL_CANDIDATO", "Candidato")
# Cada cuánto se vuelve a validar la sesión.
SESION_CACHE_SEGUNDOS = int(os.getenv("SESION_CACHE_SEGUNDOS", "30"))
# Cookie de sesión.
SESSION_COOKIE_NAME = "bg_session"
# true solo con HTTPS.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
# desarrollo | produccion
ENTORNO = os.getenv("ENTORNO", "desarrollo").lower()
# Dirección de la página.
APP_URL = os.getenv("APP_URL", "http://localhost:5173").rstrip("/")
# Orígenes permitidos, separados por comas.
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", APP_URL).split(",") if o.strip()]
# Carpeta de documentos subidos.
ARCHIVOS_DIR = Path(os.getenv("ARCHIVOS_DIR", str(Path(__file__).resolve().parents[3] / "archivos")))
# Tamaño máximo de una petición.
MAX_BODY_MB = int(os.getenv("MAX_BODY_MB", "40"))
# Empresa por defecto.
COMPANY_NAME = os.getenv("COMPANY_NAME", "BATALLA GEOTECH")
# Crear tablas al arrancar.
AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "true").lower() == "true"
