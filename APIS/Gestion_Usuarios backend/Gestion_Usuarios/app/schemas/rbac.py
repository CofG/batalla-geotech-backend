from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class SistemaCrear(BaseModel):
    codigo: str = Field(min_length=2, max_length=50)
    nombre: str = Field(min_length=2, max_length=100)
    descripcion: str | None = None
class SistemaRespuesta(SistemaCrear):
    model_config = ConfigDict(from_attributes=True)
    sistema_id: int; activo: bool; created_at: datetime; updated_at: datetime
class SistemaActualizar(BaseModel):
    codigo: str | None = Field(default=None, min_length=2, max_length=50)
    nombre: str | None = Field(default=None, min_length=2, max_length=100)
    descripcion: str | None = None
    activo: bool | None = None
class RolCrear(BaseModel):
    sistema_id: int; nombre: str = Field(min_length=2, max_length=50); descripcion: str | None = None
class RolRespuesta(RolCrear):
    model_config = ConfigDict(from_attributes=True)
    rol_id: int; activo: bool; created_at: datetime; updated_at: datetime
class RolActualizar(BaseModel):
    sistema_id: int | None = None
    nombre: str | None = Field(default=None, min_length=2, max_length=50)
    descripcion: str | None = None
    activo: bool | None = None
class ModuloCrear(BaseModel):
    sistema_id: int; codigo: str = Field(min_length=2, max_length=100); nombre: str = Field(min_length=2, max_length=100); descripcion: str | None = None
class ModuloRespuesta(ModuloCrear):
    model_config = ConfigDict(from_attributes=True)
    modulo_id: int; activo: bool; created_at: datetime; updated_at: datetime
class ModuloActualizar(BaseModel):
    sistema_id: int | None = None
    codigo: str | None = Field(default=None, min_length=2, max_length=100)
    nombre: str | None = Field(default=None, min_length=2, max_length=100)
    descripcion: str | None = None
    activo: bool | None = None
class PermisoCrear(BaseModel):
    modulo_id: int; accion: str = Field(min_length=2, max_length=50); descripcion: str | None = None
class PermisoRespuesta(PermisoCrear):
    model_config = ConfigDict(from_attributes=True)
    permiso_id: int; activo: bool; created_at: datetime; updated_at: datetime
class PermisoActualizar(BaseModel):
    modulo_id: int | None = None
    accion: str | None = Field(default=None, min_length=2, max_length=50)
    descripcion: str | None = None
    activo: bool | None = None
