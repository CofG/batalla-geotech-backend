from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Reclutamiento.app.core.database import Base
from Reclutamiento.app.models.usuario import FechaHora


class Examen(Base):
    __tablename__ = "vacancy_exams"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancies.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(Unicode(300))
    description: Mapped[str | None] = mapped_column(UnicodeText)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(FechaHora, server_default=func.sysdatetimeoffset())

    preguntas: Mapped[list["PreguntaExamen"]] = relationship(
        order_by="PreguntaExamen.sort_order", cascade="all, delete-orphan", passive_deletes=True)


class PreguntaExamen(Base):
    __tablename__ = "exam_questions"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    exam_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("vacancy_exams.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(UnicodeText)
    type: Mapped[str] = mapped_column(Unicode(32))
    points: Mapped[int] = mapped_column(Integer, default=10)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    opciones: Mapped[list["OpcionPregunta"]] = relationship(
        order_by="OpcionPregunta.sort_order", cascade="all, delete-orphan", passive_deletes=True)


class OpcionPregunta(Base):
    __tablename__ = "exam_question_options"

    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    question_id: Mapped[str] = mapped_column(Unicode(128), ForeignKey("exam_questions.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(Unicode(1000))
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
