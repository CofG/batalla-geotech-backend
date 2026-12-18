# Datos de entrada y salida de autenticación y perfil.
from typing import Literal

from pydantic import BaseModel


class LoginEntrada(BaseModel):
    email: str = ""
    password: str = ""


class RegistroEntrada(BaseModel):
    email: str = ""
    password: str = ""
    fullName: str | None = None


class PerfilEntrada(BaseModel):
    firstName: str = ""
    lastName: str = ""
    phone: str = ""
    gender: str = "Preferir no decir"
    birthDate: str = ""
    cityResidence: str = ""
    disabilityDeclaration: str = "Sin discapacidad"
    disabilityDetails: str | None = None


class RecuperacionEntrada(BaseModel):
    email: str = ""


class RestablecerEntrada(BaseModel):
    token: str = ""
    newPassword: str = ""


class RecuperacionRespuesta(BaseModel):
    message: str
    # Solo en desarrollo
    devResetToken: str | None = None
    devResetUrl: str | None = None
    expiresInMinutes: int | None = None


class MensajeRespuesta(BaseModel):
    message: str


class UsuarioRespuesta(BaseModel):
    id: str
    uid: str | None = None
    email: str
    fullName: str
    role: Literal["candidate", "company", "admin"]
    status: Literal["active", "inactive"]
    authProvider: Literal["local", "google"]
    avatarUrl: str | None = None
    tokenVersion: int
    createdAt: str


class PerfilRespuesta(BaseModel):
    id: str
    userId: str
    firstName: str
    lastName: str
    email: str
    phone: str
    gender: str
    birthDate: str
    cityResidence: str
    disabilityDeclaration: str
    disabilityDetails: str | None = None
    isComplete: bool


class SesionRespuesta(BaseModel):
    user: UsuarioRespuesta
    token: str


class MeRespuesta(BaseModel):
    user: UsuarioRespuesta | None
    profile: PerfilRespuesta | None


class PerfilEnvoltura(BaseModel):
    profile: PerfilRespuesta | None


class ConfigRespuesta(BaseModel):
    companyConfigured: bool
