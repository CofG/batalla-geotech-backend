from __future__ import annotations
from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, DateTime, Integer, String, Unicode, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from Gestion_Usuarios.app.core.database import Base
if TYPE_CHECKING:
    from Gestion_Usuarios.app.models.rol import Rol
    from Gestion_Usuarios.app.models.modulo import Modulo


class Sistema(Base):
    __tablename__ = "sistemas"
    sistema_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(Unicode(100), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Unicode(250))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    roles: Mapped[list["Rol"]] = relationship("Rol", back_populates="sistema")
    modulos: Mapped[list["Modulo"]] = relationship("Modulo", back_populates="sistema")
