from __future__ import annotations
from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, Unicode, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from Gestion_Usuarios.app.core.database import Base
if TYPE_CHECKING:
    from Gestion_Usuarios.app.models.sistema import Sistema


class Rol(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("sistema_id", "nombre", name="UQ_roles_sistema_nombre"),)
    rol_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sistema_id: Mapped[int] = mapped_column(ForeignKey("sistemas.sistema_id"), nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Unicode(250))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    sistema: Mapped["Sistema"] = relationship("Sistema", back_populates="roles")
