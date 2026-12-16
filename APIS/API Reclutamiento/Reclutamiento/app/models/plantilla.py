from datetime import datetime

from sqlalchemy import JSON, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class Plantilla(Base):
    """Plantillas reutilizables de convocatoria. Las listas se guardan como texto JSON."""

    __tablename__ = "plantillas_vacante"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    name: Mapped[str] = mapped_column("nombre", Unicode(300), nullable=False)
    title: Mapped[str] = mapped_column("titulo", Unicode(300), nullable=False)
    company_name: Mapped[str | None] = mapped_column("nombre_empresa", Unicode(300))
    area: Mapped[str] = mapped_column(Unicode(300), nullable=False)
    location: Mapped[str] = mapped_column("ubicacion", Unicode(300), nullable=False)
    work_type: Mapped[str] = mapped_column("modalidad", Unicode(64), nullable=False)
    contract_type: Mapped[str] = mapped_column("tipo_contrato", Unicode(64), nullable=False)
    description: Mapped[str] = mapped_column("descripcion", UnicodeText, nullable=False)
    requirements: Mapped[list] = mapped_column("requisitos", JSON, nullable=False, default=list)
    selection_process: Mapped[list] = mapped_column("proceso_seleccion", JSON, nullable=False, default=list)
    about_company: Mapped[str | None] = mapped_column("sobre_empresa", UnicodeText)
    about_company_image: Mapped[str | None] = mapped_column("imagen_sobre_empresa", UnicodeText)
    benefits: Mapped[list] = mapped_column("beneficios", JSON, nullable=False, default=list)
    measurement_requirements: Mapped[list] = mapped_column("requisitos_medicion", JSON, nullable=False, default=list)
    required_documents: Mapped[list] = mapped_column("documentos_requeridos", JSON, nullable=False, default=list)
    created_by_user_id: Mapped[int | None] = mapped_column("creado_por_usuario_id", Integer)  # dbo.usuarios.usuario_id
    created_at: Mapped[datetime] = mapped_column("creado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column("actualizado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
