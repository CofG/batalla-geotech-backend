# Perfil del candidato. La cuenta está en Gestión de Usuarios.
from datetime import datetime

from sqlalchemy import Boolean, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class PerfilCandidato(Base):
    __tablename__ = "perfiles_candidato"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    user_id: Mapped[int] = mapped_column("usuario_id", Integer, unique=True, nullable=False)  # id de Gestión de Usuarios
    first_name: Mapped[str] = mapped_column("nombres", Unicode(200), nullable=False, default="")
    last_name: Mapped[str] = mapped_column("apellidos", Unicode(200), nullable=False, default="")
    email: Mapped[str] = mapped_column("correo", Unicode(320), nullable=False)
    phone: Mapped[str] = mapped_column("telefono", Unicode(64), nullable=False, default="")
    gender: Mapped[str] = mapped_column("genero", Unicode(64), nullable=False, default="Preferir no decir")
    birth_date: Mapped[str] = mapped_column("fecha_nacimiento", Unicode(32), nullable=False, default="")
    city_residence: Mapped[str] = mapped_column("ciudad_residencia", Unicode(200), nullable=False, default="")
    disability_declaration: Mapped[str] = mapped_column("declaracion_discapacidad", Unicode(100), nullable=False, default="Sin discapacidad")
    disability_details: Mapped[str | None] = mapped_column("detalle_discapacidad", UnicodeText)
    is_complete: Mapped[bool] = mapped_column("esta_completo", Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column("actualizado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
