from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UsuarioRolSistemaCrear(BaseModel):
    usuario_id: int
    sistema_id: int
    rol_id: int


class UsuarioRolSistemaRespuesta(UsuarioRolSistemaCrear):
    model_config = ConfigDict(from_attributes=True)
    usuario_rol_sistema_id: int
    created_at: datetime
    updated_at: datetime


class RolPermisoRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rol_permiso_id: int
    rol_id: int
    permiso_id: int
    created_at: datetime
