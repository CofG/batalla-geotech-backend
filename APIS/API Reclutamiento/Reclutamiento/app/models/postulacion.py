# Tablas de postulaciones, documentos y exámenes rendidos.
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.dialects.mssql import DATETIMEOFFSET
from sqlalchemy.orm import Mapped, mapped_column

from Reclutamiento.app.core.database import Base


class Postulacion(Base):
    __tablename__ = "postulaciones"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    vacancy_id: Mapped[str] = mapped_column("vacante_id", ForeignKey("vacantes.id"), nullable=False)
    candidate_id: Mapped[int] = mapped_column("candidato_id", Integer, nullable=False)  # id de Gestión de Usuarios
    # Copia del perfil al postular
    candidate_profile_snapshot: Mapped[dict] = mapped_column("copia_perfil_candidato", JSON, nullable=False)
    current_stage_index: Mapped[int] = mapped_column("indice_etapa_actual", Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column("estado", Unicode(64), nullable=False, default="Postulado")
    match_score_percentage: Mapped[int] = mapped_column("porcentaje_coincidencia", Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column("notas", UnicodeText)
    submitted_at: Mapped[datetime] = mapped_column("enviado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
    updated_at: Mapped[datetime] = mapped_column("actualizado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())


class RespuestaMedicion(Base):
    # Autoevaluación 0-5 por habilidad
    __tablename__ = "postulacion_respuestas_medicion"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column("postulacion_id", ForeignKey("postulaciones.id"), nullable=False)
    requirement_id: Mapped[str] = mapped_column("requisito_id", Unicode(128), nullable=False)
    skill_name: Mapped[str] = mapped_column("habilidad", Unicode(300), nullable=False)
    score: Mapped[int] = mapped_column("puntaje", Integer, nullable=False, default=0)


class DocumentoPostulacion(Base):
    __tablename__ = "postulacion_documentos"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column("postulacion_id", ForeignKey("postulaciones.id"), nullable=False)
    document_id: Mapped[str] = mapped_column("documento_id", Unicode(128), nullable=False)
    document_name: Mapped[str] = mapped_column("nombre_documento", Unicode(500), nullable=False)
    file_name: Mapped[str] = mapped_column("nombre_archivo", Unicode(500), nullable=False)
    file_size: Mapped[str] = mapped_column("tamano_archivo", Unicode(64), nullable=False)
    # Referencia al archivo en disco
    file_url: Mapped[str] = mapped_column("url_archivo", UnicodeText, nullable=False)
    storage_provider: Mapped[str] = mapped_column("proveedor_almacenamiento", Unicode(32), nullable=False, default="local")
    status: Mapped[str] = mapped_column("estado", Unicode(64), nullable=False, default="Pendiente de revisión")
    comentario_rechazo: Mapped[str | None] = mapped_column(UnicodeText)
    resubmitted_at: Mapped[datetime | None] = mapped_column("reenviado_en", DATETIMEOFFSET)
    reviewed_by_user_id: Mapped[int | None] = mapped_column("revisado_por_usuario_id", Integer)  # id de Gestión de Usuarios
    updated_at: Mapped[datetime] = mapped_column("actualizado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())


class EnvioExamen(Base):
    __tablename__ = "examen_envios"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    application_id: Mapped[str] = mapped_column("postulacion_id", ForeignKey("postulaciones.id"), nullable=False)
    exam_id: Mapped[str] = mapped_column("examen_id", ForeignKey("examenes_vacante.id"), nullable=False)
    exam_title: Mapped[str] = mapped_column("titulo_examen", Unicode(300), nullable=False)
    total_score: Mapped[int] = mapped_column("puntaje_total", Integer, nullable=False, default=0)
    max_score: Mapped[int] = mapped_column("puntaje_maximo", Integer, nullable=False, default=0)
    needs_manual_review: Mapped[bool] = mapped_column("requiere_revision_manual", Boolean, nullable=False, default=False)
    warnings_count: Mapped[int] = mapped_column("cantidad_advertencias", Integer, nullable=False, default=0)
    auto_submitted_by_warnings: Mapped[bool] = mapped_column("enviado_auto_por_advertencias", Boolean, nullable=False, default=False)
    submitted_at: Mapped[datetime] = mapped_column("enviado_en", DATETIMEOFFSET, nullable=False, server_default=func.sysdatetimeoffset())
    graded_at: Mapped[datetime | None] = mapped_column("calificado_en", DATETIMEOFFSET)
    profile_label: Mapped[str | None] = mapped_column("etiqueta_perfil", Unicode(100))  # Juicio Situacional


class RespuestaExamen(Base):
    __tablename__ = "examen_envio_respuestas"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    submission_id: Mapped[str] = mapped_column("envio_id", ForeignKey("examen_envios.id"), nullable=False)
    question_id: Mapped[str] = mapped_column("pregunta_id", ForeignKey("preguntas_examen.id"), nullable=False)
    text_answer: Mapped[str | None] = mapped_column("respuesta_texto", UnicodeText)
    points_awarded: Mapped[int] = mapped_column("puntos_otorgados", Integer, nullable=False, default=0)
    likert_value: Mapped[int | None] = mapped_column("valor_likert", Integer)  # Mini-IPIP
    best_option_index: Mapped[int | None] = mapped_column("opcion_mejor", Integer)  # Juicio Situacional
    worst_option_index: Mapped[int | None] = mapped_column("opcion_peor", Integer)


class OpcionSeleccionada(Base):
    __tablename__ = "examen_envio_opciones"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    submission_answer_id: Mapped[str] = mapped_column("respuesta_envio_id", ForeignKey("examen_envio_respuestas.id"), nullable=False)
    option_id: Mapped[str | None] = mapped_column("opcion_id", ForeignKey("opciones_pregunta.id"))
    option_index: Mapped[int] = mapped_column("indice_opcion", Integer, nullable=False)


class RasgoEnvio(Base):
    # Resultado de Mini-IPIP por rasgo
    __tablename__ = "examen_envio_rasgos"
    id: Mapped[str] = mapped_column(Unicode(128), primary_key=True)
    submission_id: Mapped[str] = mapped_column("envio_id", ForeignKey("examen_envios.id"), nullable=False)
    trait: Mapped[str] = mapped_column("rasgo", Unicode(32), nullable=False)
    label: Mapped[str] = mapped_column("etiqueta", Unicode(64), nullable=False)
    score: Mapped[int] = mapped_column("puntaje", Integer, nullable=False)
    max_score: Mapped[int] = mapped_column("puntaje_maximo", Integer, nullable=False)
    band: Mapped[str] = mapped_column("nivel", Unicode(16), nullable=False)
    interpretation: Mapped[str] = mapped_column("interpretacion", Unicode(500), nullable=False)
    sort_order: Mapped[int] = mapped_column("orden", Integer, nullable=False, default=0)
