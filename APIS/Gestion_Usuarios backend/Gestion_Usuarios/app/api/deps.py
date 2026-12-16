from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func
from sqlalchemy.orm import Session

from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.core.security import decode_access_token
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.models.asignacion import RolPermiso, UsuarioRolSistema
from Gestion_Usuarios.app.models.modulo import Modulo
from Gestion_Usuarios.app.models.permiso import Permiso
from Gestion_Usuarios.app.models.rol import Rol

esquema_bearer = HTTPBearer(auto_error=False)


def usuario_actual(credenciales: HTTPAuthorizationCredentials = Depends(esquema_bearer), db: Session = Depends(get_db)) -> Usuario:
    if not credenciales:
        raise HTTPException(401, "No autenticado", {"WWW-Authenticate": "Bearer"})
    try:
        usuario_id = int(decode_access_token(credenciales.credentials)["sub"])
    except (ValueError, KeyError):
        raise HTTPException(401, "Token inválido")
    usuario = db.get(Usuario, usuario_id)
    if not usuario or not usuario.activo:
        raise HTTPException(401, "Usuario inactivo")
    return usuario


def requiere_permiso(codigo_modulo: str, accion: str):
    """Autoriza mediante las asignaciones y permisos RBAC ya existentes."""
    codigo_normalizado = codigo_modulo.strip().upper()
    accion_normalizada = accion.strip().upper()

    def validar(
        usuario: Usuario = Depends(usuario_actual),
        db: Session = Depends(get_db),
    ) -> Usuario:
        tiene_permiso = (
            db.query(RolPermiso.rol_permiso_id)
            .join(Permiso, RolPermiso.permiso_id == Permiso.permiso_id)
            .join(Modulo, Permiso.modulo_id == Modulo.modulo_id)
            .join(Rol, RolPermiso.rol_id == Rol.rol_id)
            .join(UsuarioRolSistema, UsuarioRolSistema.rol_id == Rol.rol_id)
            .filter(
                UsuarioRolSistema.usuario_id == usuario.usuario_id,
                UsuarioRolSistema.sistema_id == Modulo.sistema_id,
                Rol.sistema_id == Modulo.sistema_id,
                # SQL Server admite "= 1", no "IS 1" para columnas BIT.
                Rol.activo == True,  # noqa: E712
                Modulo.activo == True,  # noqa: E712
                Permiso.activo == True,  # noqa: E712
                func.upper(Modulo.codigo) == codigo_normalizado,
                func.upper(Permiso.accion) == accion_normalizada,
            )
            .first()
        )
        if not tiene_permiso:
            raise HTTPException(403, f"No tiene el permiso {codigo_normalizado} + {accion_normalizada}")
        return usuario

    return validar
