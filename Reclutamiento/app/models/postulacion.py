from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Reclutamiento.app.core.database import Base
from Reclutamiento.app.models.usuario import FechaHora


class Postulacion(Base):
    __tablename__ = "job_applications"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("users.id", ondelete="CASCADE"))
    candidate_profile_snapshot: Mapped[str] = mapped_column(UnicodeText)  # JSON en texto
    current_stage_index: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(Unicode(64), default="Postulado")
    match_score_percentage: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(UnicodeText)
    submitted_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())

    respuestas_medicion: Mapped[list["RespuestaMedicion"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True)
    documentos: Mapped[list["DocumentoPostulacion"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True)
    entregas: Mapped[list["EntregaExamen"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True)


class RespuestaMedicion(Base):
    __tablename__ = "application_measurement_answers"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("job_applications.id", ondelete="CASCADE"))
    requirement_id: Mapped[str] = mapped_column(Unicode(128))
    skill_name: Mapped[str] = mapped_column(Unicode(300))
    score: Mapped[int] = mapped_column(Integer, default=0)


class DocumentoPostulacion(Base):
    __tablename__ = "application_documents"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("job_applications.id", ondelete="CASCADE"))
    document_id: Mapped[str] = mapped_column(Unicode(128))
    document_name: Mapped[str] = mapped_column(Unicode(500))
    file_name: Mapped[str] = mapped_column(Unicode(500))
    file_size: Mapped[str] = mapped_column(Unicode(64))
    file_url: Mapped[str] = mapped_column(UnicodeText)
    storage_provider: Mapped[str] = mapped_column(Unicode(32), default="local")
    status: Mapped[str] = mapped_column(Unicode(64), default="Pendiente de revisión")
    comentario_rechazo: Mapped[str | None] = mapped_column(UnicodeText)
    resubmitted_at: Mapped[datetime | None] = mapped_column(FechaHora)
    # NO ACTION en la base: se pone en NULL desde el código al borrar un usuario.
    reviewed_by_user_id: Mapped[str | None] = mapped_column(Unicode(128), ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())


class EntregaExamen(Base):
    __tablename__ = "exam_submissions"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("job_applications.id", ondelete="CASCADE"))
    # NO ACTION en la base: las entregas de un examen eliminado se borran desde el código.
    exam_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancy_exams.id"))
    exam_title: Mapped[str] = mapped_column(Unicode(300))
    total_score: Mapped[int] = mapped_column(Integer, default=0)
    max_score: Mapped[int] = mapped_column(Integer, default=0)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, default=False)
    warnings_count: Mapped[int] = mapped_column(Integer, default=0)
    auto_submitted_by_warnings: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())
    graded_at: Mapped[datetime | None] = mapped_column(FechaHora)

    respuestas: Mapped[list["RespuestaEntrega"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True)


class RespuestaEntrega(Base):
    __tablename__ = "exam_submission_answers"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    submission_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("exam_submissions.id", ondelete="CASCADE"))
    # NO ACTION en la base: las respuestas de una pregunta eliminada se borran desde el código.
    question_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("exam_questions.id"))
    text_answer: Mapped[str | None] = mapped_column(UnicodeText)
    points_awarded: Mapped[int] = mapped_column(Integer, default=0)

    opciones_marcadas: Mapped[list["OpcionMarcada"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True)


class OpcionMarcada(Base):
    __tablename__ = "exam_submission_selected_options"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    submission_answer_id: Mapped[str] = mapped_column(
        Unicode(128), ForeignKey("exam_submission_answers.id", ondelete="CASCADE"))
    # NO ACTION en la base: se pone en NULL desde el código cuando se recrean las opciones.
    option_id: Mapped[str | None] = mapped_column(Unicode(128), ForeignKey("exam_question_options.id"))
    option_index: Mapped[int] = mapped_column(Integer)
