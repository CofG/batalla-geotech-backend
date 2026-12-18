# Consultas de postulaciones.
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from Reclutamiento.app.models.postulacion import (
    DocumentoPostulacion, EnvioExamen, OpcionSeleccionada, Postulacion, RasgoEnvio, RespuestaExamen, RespuestaMedicion,
)
from Reclutamiento.app.models.examen import Pregunta
from Reclutamiento.app.models.usuario import PerfilCandidato
from Reclutamiento.app.models.vacante import RequisitoMedicion, VacanteDocumento, VacanteEtapa
from Reclutamiento.app.repositories.vacante_repository import agrupar


class PostulacionRepository:
    @staticmethod
    def get_all(db: Session, candidato_id: str | None, vacancy_id: str | None) -> list[Postulacion]:
        """Sin candidato_id trae todas."""
        consulta = db.query(Postulacion)
        if candidato_id:
            consulta = consulta.filter(Postulacion.candidate_id == candidato_id)
        if vacancy_id:
            consulta = consulta.filter(Postulacion.vacancy_id == vacancy_id)
        return consulta.order_by(Postulacion.submitted_at.desc()).all()

    @staticmethod
    def get_by_id(db: Session, postulacion_id: str) -> Postulacion | None:
        return db.get(Postulacion, postulacion_id)

    @staticmethod
    def existe(db: Session, vacancy_id: str, candidato_id: str) -> bool:
        return db.query(Postulacion.id).filter(
            Postulacion.vacancy_id == vacancy_id, Postulacion.candidate_id == candidato_id
        ).first() is not None

    @staticmethod
    def ids_de_vacante(db: Session, vacancy_id: str) -> list[str]:
        return [fila.id for fila in db.query(Postulacion.id).filter(Postulacion.vacancy_id == vacancy_id)]

    @staticmethod
    def requisitos_medicion(db: Session, vacancy_id: str) -> list[RequisitoMedicion]:
        return db.query(RequisitoMedicion).filter(RequisitoMedicion.vacancy_id == vacancy_id).all()

    @staticmethod
    def contar_etapas(db: Session, vacancy_id: str) -> int:
        return db.query(func.count(VacanteEtapa.id)).filter(VacanteEtapa.vacancy_id == vacancy_id).scalar() or 0

    @staticmethod
    def get_hijos(db: Session, ids: list[str]) -> dict:
        """Respuestas, documentos y exámenes de varias postulaciones."""
        envios = db.query(EnvioExamen).filter(EnvioExamen.application_id.in_(ids)).order_by(EnvioExamen.submitted_at).all()
        respuestas = (db.query(RespuestaExamen).join(Pregunta, Pregunta.id == RespuestaExamen.question_id)
                      .filter(RespuestaExamen.submission_id.in_([e.id for e in envios] or [""]))
                      .order_by(Pregunta.sort_order).all())
        seleccionadas = db.query(OpcionSeleccionada).filter(
            OpcionSeleccionada.submission_answer_id.in_([r.id for r in respuestas] or [""])
        ).all()
        return {
            "mediciones": agrupar(db.query(RespuestaMedicion).filter(RespuestaMedicion.application_id.in_(ids)).all(), "application_id"),
            "documentos": agrupar(db.query(DocumentoPostulacion)
                                  .outerjoin(VacanteDocumento, VacanteDocumento.id == DocumentoPostulacion.document_id)
                                  .filter(DocumentoPostulacion.application_id.in_(ids))
                                  .order_by(VacanteDocumento.sort_order, DocumentoPostulacion.document_name).all(), "application_id"),
            "envios": agrupar(envios, "application_id"),
            "respuestas": agrupar(respuestas, "submission_id"),
            "seleccionadas": agrupar(seleccionadas, "submission_answer_id"),
            "rasgos": agrupar(db.query(RasgoEnvio).filter(RasgoEnvio.submission_id.in_([e.id for e in envios] or [""]))
                              .order_by(RasgoEnvio.sort_order).all(), "submission_id"),
        }

    @staticmethod
    def crear(db: Session, perfil: PerfilCandidato, postulacion: Postulacion, hijos: list) -> None:
        try:
            db.add(perfil)
            db.add(postulacion)
            db.flush()
            db.add_all(hijos)
            db.commit()
        except IntegrityError:
            # Una sola postulación por vacante
            db.rollback()
            raise HTTPException(409, "Ya enviaste una postulación para esta convocatoria.")
        db.refresh(postulacion)

    # ---------- Documentos ----------
    @staticmethod
    def get_documento(db: Session, postulacion_id: str, documento_id: str) -> DocumentoPostulacion | None:
        return db.query(DocumentoPostulacion).filter(
            DocumentoPostulacion.application_id == postulacion_id, DocumentoPostulacion.document_id == documento_id
        ).first()

    # ---------- Exámenes ----------
    @staticmethod
    def get_envio(db: Session, envio_id: str) -> EnvioExamen | None:
        return db.get(EnvioExamen, envio_id)

    @staticmethod
    def existe_envio(db: Session, postulacion_id: str, examen_id: str) -> bool:
        return db.query(EnvioExamen.id).filter(
            EnvioExamen.application_id == postulacion_id, EnvioExamen.exam_id == examen_id
        ).first() is not None

    @staticmethod
    def respuestas_de_envio(db: Session, envio_id: str) -> list[RespuestaExamen]:
        return db.query(RespuestaExamen).filter(RespuestaExamen.submission_id == envio_id).all()

    @staticmethod
    def crear_envio(db: Session, envio: EnvioExamen, respuestas: list[tuple[RespuestaExamen, list[OpcionSeleccionada]]],
                    rasgos: list[RasgoEnvio] = ()) -> None:
        try:
            db.add(envio)
            db.flush()
            for respuesta, seleccionadas in respuestas:
                db.add(respuesta)
                db.flush()
                db.add_all(seleccionadas)
            db.add_all(rasgos)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Ya enviaste tus respuestas para esta evaluación.")

    @staticmethod
    def guardar(db: Session, *objetos) -> None:
        db.add_all(objetos)
        db.commit()
        for obj in objetos:
            db.refresh(obj)

    @staticmethod
    def delete(db: Session, postulacion: Postulacion) -> None:
        db.delete(postulacion)  # borra en cascada
        db.commit()


__all__ = ["PostulacionRepository"]
