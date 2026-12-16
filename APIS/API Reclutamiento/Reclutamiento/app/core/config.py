"""Configuración leída desde Reclutamiento/.env (mismo patrón que Gestion_Usuarios)."""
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
# Nuestras tablas van en este esquema, aparte de las de Gestión de Usuarios (dbo.usuarios, dbo.roles...).
# Si se cambia, cambiarlo también en migrations/001_esquema_inicial.sql.
ESQUEMA_BD = "reclutamiento"
# API de Gestión de Usuarios: única fuente de usuarios, contraseñas y roles.
USUARIOS_API_URL = required_env("USUARIOS_API_URL").rstrip("/")
# Cuenta de servicio (ver scripts_gestion_usuarios/001_registrar_sistema_reclutamiento.sql).
# Solo se usa para lo que un usuario sin sesión no puede hacer: registrar candidatos,
# restablecer contraseñas olvidadas y el panel de usuarios.
USUARIOS_API_SERVICIO_USUARIO = required_env("USUARIOS_API_SERVICIO_USUARIO")
USUARIOS_API_SERVICIO_PASSWORD = required_env("USUARIOS_API_SERVICIO_PASSWORD")
# Código del sistema y nombres de sus roles en Gestión de Usuarios (dbo.sistemas / dbo.roles).
SISTEMA_CODIGO = os.getenv("SISTEMA_CODIGO", "RECLUTAMIENTO")
ROL_ADMINISTRADOR = os.getenv("ROL_ADMINISTRADOR", "Administrador")  # reclutador / RR. HH.
ROL_CANDIDATO = os.getenv("ROL_CANDIDATO", "Candidato")
# Segundos que se reutiliza la validación de un token antes de volver a preguntar a /mis-permisos.
SESION_CACHE_SEGUNDOS = int(os.getenv("SESION_CACHE_SEGUNDOS", "30"))
# Cookie donde se guarda el JWT de Batalla para recargar la página; el frontend no la lee, solo la envía.
SESSION_COOKIE_NAME = "bg_session"
# true solo cuando el sitio esté en HTTPS.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
# "desarrollo": la recuperación de contraseña devuelve el código en la respuesta (aún no se envían correos).
# "produccion": nunca lo devuelve.
ENTORNO = os.getenv("ENTORNO", "desarrollo").lower()
# Dirección del frontend, para armar el enlace de recuperación si la petición no trae Origin.
APP_URL = os.getenv("APP_URL", "http://localhost:5173").rstrip("/")
# Páginas que pueden llamar a la API directamente (cuando el frontend usa VITE_API_URL en vez del proxy de vite).
# Separadas por comas. Por defecto, solo APP_URL.
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", APP_URL).split(",") if o.strip()]
# Carpeta donde se guardan los documentos de los postulantes (antes iban dentro de la BD).
ARCHIVOS_DIR = Path(os.getenv("ARCHIVOS_DIR", str(Path(__file__).resolve().parents[3] / "archivos")))
# Tamaño máximo de una petición (los archivos llegan en base64 dentro del JSON).
MAX_BODY_MB = int(os.getenv("MAX_BODY_MB", "40"))
# Empresa por defecto en convocatorias que no indican una.
COMPANY_NAME = os.getenv("COMPANY_NAME", "BATALLA GEOTECH")
# true: al encender, la API crea su esquema y las tablas que falten (Reclutamiento/migrations). La base de datos debe existir.
AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "true").lower() == "true"
