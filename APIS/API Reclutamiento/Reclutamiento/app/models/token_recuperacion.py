# Tabla de códigos para recuperar contraseña.
from datetime import datetime

from sqlalchemy import Integer, Unicode, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class TokenRecuperacion(Base):
    # Solo se guarda el hash del código.
    __tablename__ = "tokens_recuperacion"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    user_id: Mapped[int] = mapped_column("usuario_id", Integer, nullable=False)  # id de Gestión de Usuarios
    token_hash: Mapped[str] = mapped_column("hash_token", Unicode(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column("expira_en", DATETIMEOFFSET, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column("usado_en", DATETIMEOFFSET)
    created_at: Mapped[datetime] = mapped_column("creado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
