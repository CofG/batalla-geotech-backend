from pydantic import BaseModel


class RolSistemaRespuesta(BaseModel):
    rol_id: int
    nombre: str


class UsuarioSistemaRespuesta(BaseModel):
    usuario_id: int
    username: str
    nombre: str
    email: str
    rol: RolSistemaRespuesta


class UsuariosPorSistemaRespuesta(BaseModel):
    codigo_sistema: str
    usuarios: list[UsuarioSistemaRespuesta]
