"""Tablas de convocatorias (vacantes) y sus listas hijas. Ya existen en la BD Reclutamiento."""
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class Vacante(Base):
    __tablename__ = "vacantes"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    title: Mapped[str] = mapped_column("titulo", Unicode(300), nullable=False)
    area: Mapped[str] = mapped_column(Unicode(300), nullable=False)
    location: Mapped[str] = mapped_column("ubicacion", Unicode(300), nullable=False)
    work_type: Mapped[str] = mapped_column("modalidad", Unicode(64), nullable=False)  # Presencial | Híbrido | Remoto
    contract_type: Mapped[str] = mapped_column("tipo_contrato", Unicode(64), nullable=False)  # Tiempo Completo | Medio Tiempo | Proyecto
    description: Mapped[str] = mapped_column("descripcion", UnicodeText, nullable=False)
    about_company: Mapped[str] = mapped_column("sobre_empresa", UnicodeText, nullable=False)
    about_company_image: Mapped[str | None] = mapped_column("imagen_sobre_empresa", UnicodeText)
    exam_access_mode: Mapped[str] = mapped_column("modo_acceso_examen", Unicode(32), nullable=False, default="all_first_stage")
    status: Mapped[str] = mapped_column("estado", Unicode(32), nullable=False, default="activa")  # activa | borrador | cerrada
    company_name: Mapped[str] = mapped_column("nombre_empresa", Unicode(300), nullable=False)
    company_logo: Mapped[str | None] = mapped_column("logo_empresa", UnicodeText)
    created_by_user_id: Mapped[int | None] = mapped_column("creado_por_usuario_id", Integer)  # dbo.usuarios.usuario_id
    created_at: Mapped[datetime] = mapped_column("creado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column("actualizado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())


class VacanteRequisito(Base):
    __tablename__ = "vacante_requisitos"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    text: Mapped[str] = mapped_column("texto", UnicodeText, nullable=False)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)


class VacanteBeneficio(Base):
    __tablename__ = "vacante_beneficios"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    text: Mapped[str] = mapped_column("texto", UnicodeText, nullable=False)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)


class VacanteEtapa(Base):
    __tablename__ = "vacante_etapas"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    name: Mapped[str] = mapped_column("nombre", UnicodeText, nullable=False)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)
    is_base_stage: Mapped[bool] = mapped_column("es_etapa_base", Boolean, nullable=False, default=False)


class VacanteDocumento(Base):
    __tablename__ = "vacante_documentos_requeridos"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    name: Mapped[str] = mapped_column("nombre", Unicode(500), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column("es_obligatorio", Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)


class RequisitoMedicion(Base):
    """Habilidades que el postulante se autoevalúa de 0 a 5 (de aquí sale el % de match)."""

    __tablename__ = "requisitos_medicion"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    skill_name: Mapped[str] = mapped_column("habilidad", Unicode(300), nullable=False)
    category: Mapped[str] = mapped_column("categoria", Unicode(32), nullable=False)  # tecnica | herramienta | idioma | blanda
    description: Mapped[str | None] = mapped_column("descripcion", UnicodeText)
    min_score_expected: Mapped[int] = mapped_column("puntaje_minimo_esperado", Integer, nullable=False, default=3)
    is_mandatory: Mapped[bool] = mapped_column("es_obligatorio", Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)
