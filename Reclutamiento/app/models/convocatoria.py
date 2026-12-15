from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Reclutamiento.app.core.database import Base
from Reclutamiento.app.models.usuario import FechaHora


class PlantillaConvocatoria(Base):
    __tablename__ = "vacancy_templates"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    name: Mapped[str] = mapped_column(Unicode(300))
    title: Mapped[str] = mapped_column(Unicode(300))
    company_name: Mapped[str | None] = mapped_column(Unicode(300))
    area: Mapped[str] = mapped_column(Unicode(300))
    location: Mapped[str] = mapped_column(Unicode(300))
    work_type: Mapped[str] = mapped_column(Unicode(64))
    contract_type: Mapped[str] = mapped_column(Unicode(64))
    description: Mapped[str] = mapped_column(UnicodeText)
    # Listas guardadas como JSON en texto
    requirements: Mapped[str] = mapped_column(UnicodeText, default="[]")
    selection_process: Mapped[str] = mapped_column(UnicodeText, default="[]")
    about_company: Mapped[str | None] = mapped_column(UnicodeText)
    about_company_image: Mapped[str | None] = mapped_column(UnicodeText)
    benefits: Mapped[str] = mapped_column(UnicodeText, default="[]")
    measurement_requirements: Mapped[str] = mapped_column(UnicodeText, default="[]")
    required_documents: Mapped[str] = mapped_column(UnicodeText, default="[]")
    created_by_user_id: Mapped[str | None] = mapped_column(Unicode(128), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())


class Convocatoria(Base):
    __tablename__ = "vacancies"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    title: Mapped[str] = mapped_column(Unicode(300))
    area: Mapped[str] = mapped_column(Unicode(300))
    location: Mapped[str] = mapped_column(Unicode(300))
    work_type: Mapped[str] = mapped_column(Unicode(64))
    contract_type: Mapped[str] = mapped_column(Unicode(64))
    description: Mapped[str] = mapped_column(UnicodeText)
    about_company: Mapped[str] = mapped_column(UnicodeText)
    about_company_image: Mapped[str | None] = mapped_column(UnicodeText)
    exam_access_mode: Mapped[str] = mapped_column(Unicode(32), default="all_first_stage")
    status: Mapped[str] = mapped_column(Unicode(32), default="activa")
    company_name: Mapped[str] = mapped_column(Unicode(300))
    company_logo: Mapped[str | None] = mapped_column(UnicodeText)
    # NO ACTION en la base: se pone en NULL desde el código al borrar un usuario.
    created_by_user_id: Mapped[str | None] = mapped_column(Unicode(128), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())

    requisitos: Mapped[list["RequisitoConvocatoria"]] = relationship(
        order_by="RequisitoConvocatoria.sort_order", cascade="all, delete-orphan", passive_deletes=True)
    beneficios: Mapped[list["BeneficioConvocatoria"]] = relationship(
        order_by="BeneficioConvocatoria.sort_order", cascade="all, delete-orphan", passive_deletes=True)
    etapas: Mapped[list["EtapaConvocatoria"]] = relationship(
        order_by="EtapaConvocatoria.sort_order", cascade="all, delete-orphan", passive_deletes=True)
    documentos_requeridos: Mapped[list["DocumentoRequerido"]] = relationship(
        order_by="DocumentoRequerido.sort_order", cascade="all, delete-orphan", passive_deletes=True)
    requisitos_medicion: Mapped[list["RequisitoMedicion"]] = relationship(
        order_by="RequisitoMedicion.sort_order", cascade="all, delete-orphan", passive_deletes=True)


class RequisitoConvocatoria(Base):
    __tablename__ = "vacancy_requirements"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(UnicodeText)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class BeneficioConvocatoria(Base):
    __tablename__ = "vacancy_benefits"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(UnicodeText)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class EtapaConvocatoria(Base):
    __tablename__ = "vacancy_stages"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(UnicodeText)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_base_stage: Mapped[bool] = mapped_column(Boolean, default=False)


class DocumentoRequerido(Base):
    __tablename__ = "vacancy_required_documents"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Unicode(500))
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class RequisitoMedicion(Base):
    __tablename__ = "measurement_requirements"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    skill_name: Mapped[str] = mapped_column(Unicode(300))
    category: Mapped[str] = mapped_column(Unicode(32))
    description: Mapped[str | None] = mapped_column(UnicodeText)
    min_score_expected: Mapped[int] = mapped_column(Integer, default=3)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
