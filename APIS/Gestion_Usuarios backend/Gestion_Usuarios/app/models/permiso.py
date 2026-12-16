from __future__ import annotations
from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, Unicode, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from Gestion_Usuarios.app.core.database import Base
if TYPE_CHECKING:
    from Gestion_Usuarios.app.models.modulo import Modulo


class Permiso(Base):
    __tablename__ = "permisos"
    __table_args__ = (UniqueConstraint("modulo_id", "accion", name="UQ_permisos_modulo_accion"),)
    permiso_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    modulo_id: Mapped[int] = mapped_column(ForeignKey("modulos.modulo_id"), nullable=False, index=True)
    accion: Mapped[str] = mapped_column(String(50), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Unicode(250))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    modulo: Mapped["Modulo"] = relationship("Modulo", back_populates="permisos")
