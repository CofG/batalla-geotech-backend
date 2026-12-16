from datetime import datetime
from pydantic import AliasChoices, BaseModel, ConfigDict, Field

class UsuarioCrear(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    nombre: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    activo: bool = True

class UsuarioActualizar(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=50)
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    email: str | None = Field(default=None, min_length=5, max_length=150)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    activo: bool | None = None

class UsuarioRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    usuario_id: int
    username: str
    nombre: str
    email: str
    activo: bool
    created_at: datetime
    updated_at: datetime

class InicioSesion(BaseModel):
    identificador: str = Field(min_length=3, max_length=150, validation_alias=AliasChoices("identificador", "email", "username"))
    password: str = Field(min_length=1, max_length=128)

class TokenRespuesta(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UsuarioRespuesta
