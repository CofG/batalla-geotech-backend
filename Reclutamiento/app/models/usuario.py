from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Reclutamiento.app.core.database import Base

FechaHora = DATETIMEOFFSET(precision=3)


class Usuario(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    uid: Mapped[str | None] = mapped_column(Unicode(128))
    email: Mapped[str] = mapped_column(Unicode(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Unicode(512))
    full_name: Mapped[str] = mapped_column(Unicode(300))
    role: Mapped[str] = mapped_column(Unicode(32), default="candidate")
    status: Mapped[str] = mapped_column(Unicode(32), default="active")
    auth_provider: Mapped[str] = mapped_column(Unicode(32), default="local")
    avatar_url: Mapped[str | None] = mapped_column(UnicodeText)
    email_verified_at: Mapped[datetime | None] = mapped_column(FechaHora)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())

    perfil: Mapped["PerfilCandidato | None"] = relationship(back_populates="usuario", uselist=False)


class PerfilCandidato(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    first_name: Mapped[str] = mapped_column(Unicode(200), default="")
    last_name: Mapped[str] = mapped_column(Unicode(200), default="")
    email: Mapped[str] = mapped_column(Unicode(320))
    phone: Mapped[str] = mapped_column(Unicode(64), default="")
    gender: Mapped[str] = mapped_column(Unicode(64), default="Preferir no decir")
    birth_date: Mapped[str] = mapped_column(Unicode(32), default="")
    city_residence: Mapped[str] = mapped_column(Unicode(200), default="")
    disability_declaration: Mapped[str] = mapped_column(Unicode(100), default="Sin discapacidad")
    disability_details: Mapped[str | None] = mapped_column(UnicodeText)
    is_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())

    usuario: Mapped[Usuario] = relationship(back_populates="perfil")


class TokenRecuperacion(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(Unicode(128), unique=True)
    expires_at: Mapped[datetime] = mapped_column(FechaHora)
    used_at: Mapped[datetime | None] = mapped_column(FechaHora)
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())


class Auditoria(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    actor_user_id: Mapped[str | None] = mapped_column(Unicode(128), ForeignKey("users.id", ondelete="SET NULL"))
    actor_email: Mapped[str | None] = mapped_column(Unicode(320))
    action: Mapped[str] = mapped_column(Unicode(100))
    entity_type: Mapped[str] = mapped_column(Unicode(64))
    entity_id: Mapped[str | None] = mapped_column(Unicode(128))
    details: Mapped[str | None] = mapped_column(UnicodeText)  # JSON en texto
    ip_address: Mapped[str | None] = mapped_column(Unicode(64))
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())


__all__ = ["Usuario", "PerfilCandidato", "TokenRecuperacion", "Auditoria", "FechaHora"]
