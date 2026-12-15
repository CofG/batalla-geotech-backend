"""Formato de salida de usuario y perfil: el mismo JSON (camelCase) que devuelve Node."""
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from Reclutamiento.app.core.http import iso
from Reclutamiento.app.models import PerfilCandidato, Usuario


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class UsuarioSesion(_Camel):
    """Usuario autenticado (equivale a AuthenticatedUser en Node)."""
    id: str
    uid: str | None
    email: str
    full_name: str
    role: Literal["candidate", "company", "admin"]
    status: Literal["active", "inactive"]
    auth_provider: Literal["local", "google"]
    avatar_url: str | None
    token_version: int
    created_at: str

    @classmethod
    def from_model(cls, row: Usuario) -> "UsuarioSesion":
        return cls(
            id=row.id,
            uid=row.uid,
            email=row.email,
            full_name=row.full_name,
            role=row.role if row.role in ("admin", "company") else "candidate",
            status="inactive" if row.status == "inactive" else "active",
            auth_provider="google" if row.auth_provider == "google" else "local",
            avatar_url=row.avatar_url,
            token_version=row.token_version or 0,
            created_at=iso(row.created_at),
        )

    def salida(self) -> dict:
        return self.model_dump(by_alias=True)


def perfil_salida(row: PerfilCandidato | None) -> dict | None:
    """Perfil del postulante. Como en Node, disabilityDetails solo aparece si tiene valor."""
    if row is None:
        return None
    data = {
        "id": row.id,
        "userId": row.user_id,
        "firstName": row.first_name,
        "lastName": row.last_name,
        "email": row.email,
        "phone": row.phone,
        "gender": row.gender or "Preferir no decir",
        "birthDate": row.birth_date,
        "cityResidence": row.city_residence,
        "disabilityDeclaration": row.disability_declaration or "Sin discapacidad",
        "isComplete": bool(row.is_complete),
    }
    if row.disability_details:
        data["disabilityDetails"] = row.disability_details
    # Mismo orden de claves que Node
    ordered = {k: data[k] for k in ["id", "userId", "firstName", "lastName", "email", "phone", "gender",
                                    "birthDate", "cityResidence", "disabilityDeclaration"]}
    if "disabilityDetails" in data:
        ordered["disabilityDetails"] = data["disabilityDetails"]
    ordered["isComplete"] = data["isComplete"]
    return ordered


__all__ = ["UsuarioSesion", "perfil_salida"]
