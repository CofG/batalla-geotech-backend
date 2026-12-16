from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from Gestion_Usuarios.app.api.deps import usuario_actual
from Gestion_Usuarios.app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.core.security import create_access_token, hash_password, verify_password
from Gestion_Usuarios.app.models import Modulo, Permiso, Rol, RolPermiso, Sistema, Usuario, UsuarioRolSistema
from Gestion_Usuarios.app.schemas.usuario import InicioSesion, TokenRespuesta, UsuarioCrear, UsuarioRespuesta

router = APIRouter(prefix="/api/autenticacion", tags=["Autenticación"])


@router.post("/configurar-inicial", response_model=UsuarioRespuesta, status_code=201)
def configurar_inicial(datos: UsuarioCrear, db: Session = Depends(get_db)):
    """Crea el primer administrador; se bloquea cuando ya existe cualquier usuario."""
    if db.query(Usuario).first():
        raise HTTPException(403, "La configuración inicial ya fue realizada")
    sistema = Sistema(codigo="GESTION_USUARIOS", nombre="Gestión de Usuarios", descripcion="Administración central")
    rol = Rol(sistema=sistema, nombre="Administrador", descripcion="Acceso total")
    usuario = Usuario(username=datos.username.strip(), nombre=datos.nombre.strip(), email=datos.email.strip().lower(), password_hash=hash_password(datos.password), activo=True)
    db.add_all([sistema, rol, usuario]); db.flush()
    db.add(UsuarioRolSistema(usuario_id=usuario.usuario_id, sistema_id=sistema.sistema_id, rol_id=rol.rol_id))
    db.commit(); db.refresh(usuario)
    return usuario


@router.post("/iniciar-sesion", response_model=TokenRespuesta)
def iniciar_sesion(datos: InicioSesion, db: Session = Depends(get_db)):
    usuario = db.query(Usuario).filter(or_(Usuario.username == datos.identificador, Usuario.email == datos.identificador.lower())).first()
    if not usuario or not usuario.activo or not verify_password(datos.password, usuario.password_hash):
        raise HTTPException(401, "Credenciales inválidas")
    return TokenRespuesta(access_token=create_access_token(usuario.usuario_id, usuario.username, "Usuario"), expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=UsuarioRespuesta.model_validate(usuario))


@router.get("/yo", response_model=UsuarioRespuesta)
def yo(usuario: Usuario = Depends(usuario_actual)):
    return usuario


@router.get("/mis-permisos")
def mis_permisos(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Devuelve los permisos efectivos del usuario para que el frontend arme su navegación."""
    asignaciones = (
        db.query(UsuarioRolSistema, Sistema, Rol)
        .select_from(UsuarioRolSistema)
        .join(Sistema, UsuarioRolSistema.sistema_id == Sistema.sistema_id)
        .join(Rol, UsuarioRolSistema.rol_id == Rol.rol_id)
        .filter(
            UsuarioRolSistema.usuario_id == usuario.usuario_id,
            UsuarioRolSistema.sistema_id == Rol.sistema_id,
            Sistema.activo == True,  # noqa: E712
            Rol.activo == True,  # noqa: E712
        )
        .all()
    )
    sistemas = {
        sistema.sistema_id: {
            "sistema_id": sistema.sistema_id,
            "codigo": sistema.codigo,
            "nombre": sistema.nombre,
            "rol": {"rol_id": rol.rol_id, "nombre": rol.nombre},
            "modulos": [],
        }
        for _, sistema, rol in asignaciones
    }

    filas_permisos = (
        db.query(
            Sistema.sistema_id.label("sistema_id"),
            Sistema.codigo.label("sistema_codigo"),
            Modulo.modulo_id.label("modulo_id"),
            Modulo.codigo.label("modulo_codigo"),
            Modulo.nombre.label("modulo_nombre"),
            Permiso.accion.label("accion"),
        )
        .select_from(UsuarioRolSistema)
        .join(Sistema, UsuarioRolSistema.sistema_id == Sistema.sistema_id)
        .join(Rol, UsuarioRolSistema.rol_id == Rol.rol_id)
        .join(RolPermiso, RolPermiso.rol_id == Rol.rol_id)
        .join(Permiso, RolPermiso.permiso_id == Permiso.permiso_id)
        .join(Modulo, Permiso.modulo_id == Modulo.modulo_id)
        .filter(
            UsuarioRolSistema.usuario_id == usuario.usuario_id,
            UsuarioRolSistema.sistema_id == Rol.sistema_id,
            UsuarioRolSistema.sistema_id == Modulo.sistema_id,
            Sistema.activo == True,  # noqa: E712
            Rol.activo == True,  # noqa: E712
            Modulo.activo == True,  # noqa: E712
            Permiso.activo == True,  # noqa: E712
        )
        .order_by(Sistema.codigo, Modulo.codigo, Permiso.accion)
        .all()
    )
    modulos_por_sistema: dict[int, dict[int, dict]] = {}
    for fila in filas_permisos:
        sistema = sistemas.get(fila.sistema_id)
        if not sistema:
            continue
        modulos = modulos_por_sistema.setdefault(fila.sistema_id, {})
        modulo = modulos.setdefault(
            fila.modulo_id,
            {
                "modulo_id": fila.modulo_id,
                "codigo": fila.modulo_codigo,
                "nombre": fila.modulo_nombre,
                "acciones": [],
            },
        )
        if fila.accion not in modulo["acciones"]:
            modulo["acciones"].append(fila.accion)

    for sistema_id, modulos in modulos_por_sistema.items():
        sistemas[sistema_id]["modulos"] = list(modulos.values())

    return {
        "usuario_id": usuario.usuario_id,
        "username": usuario.username,
        "sistemas": list(sistemas.values()),
    }
