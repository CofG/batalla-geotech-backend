# Rutas de login, registro, recuperación y perfil.
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import esquema_bearer, token_de, usuario_actual, usuario_opcional
from Reclutamiento.app.core import sesion as sesiones
from Reclutamiento.app.core.config import COOKIE_SECURE, SESSION_COOKIE_NAME
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.autenticacion import (
    ConfigRespuesta, LoginEntrada, MensajeRespuesta, MeRespuesta, PerfilEntrada, PerfilEnvoltura,
    RecuperacionEntrada, RecuperacionRespuesta, RegistroEntrada, RestablecerEntrada, SesionRespuesta,
)
from Reclutamiento.app.services.autenticacion_service import AutenticacionService, usuario_a_dict

router = APIRouter(prefix="/api", tags=["Autenticación"])


def responder_sesion(response: Response, resultado: tuple[str, int, UsuarioSesion]) -> dict:
    """Guarda el token en cookie y lo devuelve."""
    token, segundos, usuario = resultado
    response.set_cookie(
        SESSION_COOKIE_NAME, token, max_age=segundos or None,
        httponly=True, secure=COOKIE_SECURE, samesite="lax", path="/",
    )
    return {"user": usuario_a_dict(usuario), "token": token}


@router.get("/auth/config", response_model=ConfigRespuesta)
def configuracion():
    return {"companyConfigured": True}


@router.post("/auth/register", response_model=SesionRespuesta, status_code=201)
def registrar(datos: RegistroEntrada, response: Response, db: Session = Depends(get_db)):
    return responder_sesion(response, AutenticacionService.registrar_candidato(db, datos.email, datos.password, datos.fullName))


@router.post("/auth/login", response_model=SesionRespuesta)
def iniciar_sesion(datos: LoginEntrada, response: Response, db: Session = Depends(get_db)):
    return responder_sesion(response, AutenticacionService.iniciar_sesion(db, datos.email, datos.password))


# Google aún no disponible
@router.post("/auth/firebase")
def iniciar_sesion_google():
    raise HTTPException(503, "El inicio de sesión con Google no está disponible por el momento.")


# Los admin se crean en Gestión de Usuarios
@router.post("/auth/setup-admin")
def configurar_admin():
    raise HTTPException(409, "Las cuentas de Administrador se gestionan en el sistema de Gestión de Usuarios.")


@router.post("/auth/logout")
def cerrar_sesion(request: Request, response: Response, credenciales=Depends(esquema_bearer)):
    token = token_de(request, credenciales)
    if token:
        sesiones.olvidar(token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


# Recuperar contraseña
@router.post("/auth/forgot-password", response_model=RecuperacionRespuesta, response_model_exclude_none=True)
def olvide_contrasena(datos: RecuperacionEntrada, request: Request, db: Session = Depends(get_db)):
    return AutenticacionService.solicitar_recuperacion(db, datos.email, request.headers.get("origin"))


@router.post("/auth/reset-password", response_model=MensajeRespuesta)
def restablecer_contrasena(datos: RestablecerEntrada, response: Response, db: Session = Depends(get_db)):
    resultado = AutenticacionService.restablecer_contrasena(db, datos.token, datos.newPassword)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resultado


# Usuario actual
@router.get("/auth/me", response_model=MeRespuesta)
def yo(usuario: UsuarioSesion | None = Depends(usuario_opcional), db: Session = Depends(get_db)):
    if not usuario:
        return {"user": None, "profile": None}
    perfil = AutenticacionService.obtener_perfil(db, usuario.id) if usuario.role == "candidate" else None
    return {"user": usuario_a_dict(usuario), "profile": perfil}


# Perfil del candidato
@router.get("/profile", response_model=PerfilEnvoltura)
def obtener_perfil(usuario: UsuarioSesion = Depends(usuario_actual), db: Session = Depends(get_db)):
    return {"profile": AutenticacionService.obtener_perfil(db, usuario.id)}


@router.put("/profile", response_model=PerfilEnvoltura)
def guardar_perfil(datos: PerfilEntrada, usuario: UsuarioSesion = Depends(usuario_actual), db: Session = Depends(get_db)):
    return {"profile": AutenticacionService.guardar_perfil(db, usuario, datos)}
