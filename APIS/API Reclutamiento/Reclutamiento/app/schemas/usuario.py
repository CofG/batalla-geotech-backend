"""Panel de usuarios del administrador (/api/users)."""
from pydantic import BaseModel


class EstadoUsuarioEntrada(BaseModel):
    status: str = ""  # active | inactive


class RolUsuarioEntrada(BaseModel):
    role: str = ""  # candidate | company | admin


class UsuarioAdminRespuesta(BaseModel):
    id: str
    email: str
    fullName: str
    role: str
    status: str
    authProvider: str
    avatarUrl: str | None = None
    createdAt: str
    hasCompleteProfile: bool
    applicationsCount: int


class UsuariosEnvoltura(BaseModel):
    users: list[UsuarioAdminRespuesta]


class UsuarioEnvoltura(BaseModel):
    user: UsuarioAdminRespuesta
