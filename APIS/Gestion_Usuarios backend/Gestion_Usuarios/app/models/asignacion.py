from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from Gestion_Usuarios.app.core.database import Base


class UsuarioRolSistema(Base):
    __tablename__ = "usuario_roles_sistema"
    __table_args__ = (UniqueConstraint("usuario_id", "sistema_id", name="UQ_usuario_rol_sistema"),)
    usuario_rol_sistema_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.usuario_id"), nullable=False)
    sistema_id: Mapped[int] = mapped_column(ForeignKey("sistemas.sistema_id"), nullable=False)
    rol_id: Mapped[int] = mapped_column(ForeignKey("roles.rol_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class RolPermiso(Base):
    __tablename__ = "rol_permisos"
    __table_args__ = (UniqueConstraint("rol_id", "permiso_id", name="UQ_rol_permiso"),)
    rol_permiso_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("roles.rol_id"), nullable=False)
    permiso_id: Mapped[int] = mapped_column(ForeignKey("permisos.permiso_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
