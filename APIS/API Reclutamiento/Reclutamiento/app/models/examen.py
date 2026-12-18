# Tablas de exámenes: examen -> preguntas -> opciones.
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class Examen(Base):
    __tablename__ = "examenes_vacante"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    title: Mapped[str] = mapped_column("titulo", Unicode(300), nullable=False)
    description: Mapped[str | None] = mapped_column("descripcion", UnicodeText)
    is_enabled: Mapped[bool] = mapped_column("esta_habilitado", Boolean, nullable=False, default=True)
    category: Mapped[str | None] = mapped_column("categoria", Unicode(32))  # standard | mini_ipip | situational_judgment
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column("creado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())


class Pregunta(Base):
    __tablename__ = "preguntas_examen"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    exam_id: Mapped[str] = mapped_column("examen_id", ForeignKey("examenes_vacante.id"), nullable=False)
    text: Mapped[str] = mapped_column("texto", UnicodeText, nullable=False)
    type: Mapped[str] = mapped_column("tipo", Unicode(32), nullable=False)  # single_choice | multiple_choice | open_text
    points: Mapped[int] = mapped_column("puntos", Integer, nullable=False, default=10)
    trait: Mapped[str | None] = mapped_column("rasgo", Unicode(32))  # solo Mini-IPIP
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)


class Opcion(Base):
    __tablename__ = "opciones_pregunta"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    question_id: Mapped[str] = mapped_column("pregunta_id", ForeignKey("preguntas_examen.id"), nullable=False)
    label: Mapped[str] = mapped_column("texto", Unicode(1000), nullable=False)
    is_correct: Mapped[bool] = mapped_column("es_correcta", Boolean, nullable=False, default=False)
    # Solo Juicio Situacional
    best_points: Mapped[int | None] = mapped_column("puntos_mejor", Integer)
    worst_points: Mapped[int | None] = mapped_column("puntos_peor", Integer)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)
