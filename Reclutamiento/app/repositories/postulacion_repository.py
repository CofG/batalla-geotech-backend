"""Acceso a datos de postulaciones, documentos y entregas de examen (equivale a la parte de
postulaciones de backend/repositories/recruitmentRepository.ts). Las escrituras no hacen commit."""
import json
import uuid
from collections import defaultdict
from urllib.parse import quote

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.orm import Session

from Reclutamiento.app.core.http import iso
from Reclutamiento.app.models import (
    DocumentoPostulacion,
    DocumentoRequerido,
    EntregaExamen,
    EtapaConvocatoria,
    Examen,
    OpcionMarcada,
    OpcionPregunta,
    PerfilCandidato,
    Postulacion,
    PreguntaExamen,
    RequisitoMedicion,
    RespuestaEntrega,
    RespuestaMedicion,
)

_CHUNK = 1000


def _new_id() -> str:
    return str(uuid.uuid4())


def _in_chunks(db: Session, stmt_for, ids: list[str]) -> list:
    rows = []
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), _CHUNK):
        rows.extend(db.execute(stmt_for(ids[i:i + _CHUNK])).all())
    return rows


def _url_id(value: str) -> str:
    return quote(value, safe="-_.!~*'()")


def entrega_salida(sub: EntregaExamen, answers: list[dict]) -> dict:
    return {
        "id": sub.id,
        "examId": sub.exam_id,
        "examTitle": sub.exam_title,
        "answers": answers,
        "totalScore": sub.total_score,
        "maxScore": sub.max_score,
        "needsManualReview": bool(sub.needs_manual_review),
        "warningsCount": sub.warnings_count,
        "autoSubmittedByWarnings": bool(sub.auto_submitted_by_warnings),
    }


def respuesta_salida(question_id: str, selected: list[int], text_answer, points: int) -> dict:
    data: dict = {"questionId": question_id}
    if selected:
        data["selectedOptionIndexes"] = sorted(selected)
    if text_answer is not None:
        data["textAnswer"] = text_answer
    data["pointsAwarded"] = points
    return data


def _snapshot(text: str | None) -> dict:
    try:
        value = json.loads(text) if text else {}
    except json.JSONDecodeError:
        value = {}
    return value if isinstance(value, dict) else {}


class PostulacionRepository:
    # ---------- Lectura ----------

    @staticmethod
    def hydrate(db: Session, apps: list[Postulacion]) -> list[dict]:
        """Postulaciones completas, mismo JSON que Node. No trae el contenido de los archivos."""
        if not apps:
            return []
        app_ids = [a.id for a in apps]

        meas_by_app: dict[str, list] = defaultdict(list)
        for (m,) in _in_chunks(db, lambda ids: select(RespuestaMedicion).where(
                RespuestaMedicion.application_id.in_(ids)), app_ids):
            meas_by_app[m.application_id].append(m)

        D = DocumentoPostulacion
        is_embedded = case((func.left(D.file_url, 5) == "data:", 1), else_=0)
        docs_by_app: dict[str, list] = defaultdict(list)
        for d in _in_chunks(db, lambda ids: select(
                D.id, D.application_id, D.document_id, D.document_name, D.file_name, D.file_size,
                is_embedded.label("is_embedded"), D.storage_provider, D.status, D.comentario_rechazo,
                D.resubmitted_at).where(D.application_id.in_(ids)), app_ids):
            safe_url = (f"/api/applications/{_url_id(d.application_id)}/documents/{_url_id(d.document_id)}/file"
                        if d.is_embedded else "#")
            doc = {
                "id": d.id, "documentId": d.document_id, "documentName": d.document_name,
                "fileName": d.file_name, "fileSize": d.file_size, "fileUrl": safe_url,
                "storageProvider": "google_drive" if d.storage_provider == "google_drive" else "local",
                "status": d.status or "Pendiente de revisión",
            }
            if d.comentario_rechazo:
                doc["comentarioRechazo"] = d.comentario_rechazo
            if d.resubmitted_at:
                doc["resubmittedAt"] = iso(d.resubmitted_at)
            docs_by_app[d.application_id].append(doc)

        subs = [s for (s,) in _in_chunks(db, lambda ids: select(EntregaExamen).where(
            EntregaExamen.application_id.in_(ids)), app_ids)]
        subs.sort(key=lambda s: s.submitted_at)
        answers = [a for (a,) in _in_chunks(db, lambda ids: select(RespuestaEntrega).where(
            RespuestaEntrega.submission_id.in_(ids)), [s.id for s in subs])]
        selected_by_answer: dict[str, list[int]] = defaultdict(list)
        for (o,) in _in_chunks(db, lambda ids: select(OpcionMarcada).where(
                OpcionMarcada.submission_answer_id.in_(ids)), [a.id for a in answers]):
            selected_by_answer[o.submission_answer_id].append(o.option_index)
        answers_by_sub: dict[str, list[dict]] = defaultdict(list)
        for a in answers:
            answers_by_sub[a.submission_id].append(
                respuesta_salida(a.question_id, selected_by_answer.get(a.id, []), a.text_answer, a.points_awarded))
        subs_by_app: dict[str, list[dict]] = defaultdict(list)
        for s in subs:
            subs_by_app[s.application_id].append(entrega_salida(s, answers_by_sub.get(s.id, [])))

        result = []
        for a in apps:
            snapshot = _snapshot(a.candidate_profile_snapshot)
            docs = docs_by_app.get(a.id) or snapshot.get("uploadedDocuments") or []
            data = {
                "id": a.id,
                "vacancyId": a.vacancy_id,
                "candidateId": a.candidate_id,
                "candidateProfile": {**snapshot, "uploadedDocuments": docs},
                "submittedAt": iso(a.submitted_at),
                "currentStageIndex": a.current_stage_index,
                "status": a.status or "Postulado",
                "matchScorePercentage": a.match_score_percentage,
            }
            if a.notes:
                data["notes"] = a.notes
            data["answers"] = [{"requirementId": m.requirement_id, "skillName": m.skill_name, "score": m.score}
                               for m in meas_by_app.get(a.id, [])]
            data["examSubmissions"] = subs_by_app.get(a.id, [])
            result.append(data)
        return result

    @staticmethod
    def list_applications(db: Session, staff: bool, user_id: str, vacancy_id: str | None,
                          limit: int | None, offset: int | None) -> list[Postulacion]:
        stmt = select(Postulacion)
        if not staff:
            stmt = stmt.where(Postulacion.candidate_id == user_id)
        if vacancy_id:
            stmt = stmt.where(Postulacion.vacancy_id == vacancy_id)
        stmt = stmt.order_by(Postulacion.submitted_at.desc())
        if limit is not None or offset is not None:
            stmt = stmt.offset(max(0, offset or 0))
            if limit is not None:
                stmt = stmt.limit(max(0, limit))
        return list(db.scalars(stmt).all())

    @staticmethod
    def get(db: Session, application_id: str) -> Postulacion | None:
        return db.get(Postulacion, application_id)

    @staticmethod
    def find_by_vacancy_and_candidate(db: Session, vacancy_id: str, candidate_id: str) -> Postulacion | None:
        return db.scalars(select(Postulacion).where(
            Postulacion.vacancy_id == vacancy_id, Postulacion.candidate_id == candidate_id)).first()

    @staticmethod
    def measurement_requirements(db: Session, vacancy_id: str) -> list[RequisitoMedicion]:
        return list(db.scalars(select(RequisitoMedicion).where(RequisitoMedicion.vacancy_id == vacancy_id)).all())

    @staticmethod
    def required_documents(db: Session, vacancy_id: str) -> list[DocumentoRequerido]:
        return list(db.scalars(select(DocumentoRequerido).where(DocumentoRequerido.vacancy_id == vacancy_id)).all())

    @staticmethod
    def count_stages(db: Session, vacancy_id: str) -> int:
        return db.scalar(select(func.count()).select_from(EtapaConvocatoria).where(
            EtapaConvocatoria.vacancy_id == vacancy_id)) or 0

    @staticmethod
    def get_document(db: Session, application_id: str, document_id: str) -> DocumentoPostulacion | None:
        return db.scalars(select(DocumentoPostulacion).where(
            DocumentoPostulacion.application_id == application_id,
            DocumentoPostulacion.document_id == document_id)).first()

    @staticmethod
    def get_document_meta(db: Session, application_id: str, document_id: str):
        """Documento sin su contenido (file_url puede pesar varios MB)."""
        D = DocumentoPostulacion
        return db.execute(select(D.id, D.document_name, D.file_name, D.status).where(
            D.application_id == application_id, D.document_id == document_id)).first()

    # ---------- Escritura ----------

    @staticmethod
    def create_application(db: Session, user_id: str, profile_update: dict, app_values: dict,
                           answers: list[dict], documents: list[dict]) -> Postulacion:
        profile = db.scalars(select(PerfilCandidato).where(PerfilCandidato.user_id == user_id)).first()
        if profile:
            for key, value in profile_update.items():
                setattr(profile, key, value)
        app = Postulacion(**app_values)
        db.add(app)
        db.flush()
        db.add_all([RespuestaMedicion(id=_new_id(), application_id=app.id, requirement_id=a["requirementId"],
                                      skill_name=a["skillName"], score=max(0, min(5, a["score"])))
                    for a in answers])
        db.add_all([DocumentoPostulacion(
            id=_new_id(), application_id=app.id, document_id=d["documentId"], document_name=d["documentName"],
            file_name=d["fileName"], file_size=d.get("fileSize") or "PDF", file_url=d.get("fileUrl") or "#",
            storage_provider="local", status="Pendiente de revisión") for d in documents])
        db.flush()
        return app

    @staticmethod
    def delete_application(db: Session, application_id: str) -> None:
        db.execute(delete(Postulacion).where(Postulacion.id == application_id))

    @staticmethod
    def find_exam(db: Session, exam_id: str, vacancy_id: str) -> Examen | None:
        return db.scalars(select(Examen).where(Examen.id == exam_id, Examen.vacancy_id == vacancy_id)).first()

    @staticmethod
    def find_submission(db: Session, application_id: str, exam_id: str) -> EntregaExamen | None:
        return db.scalars(select(EntregaExamen).where(
            EntregaExamen.application_id == application_id, EntregaExamen.exam_id == exam_id)).first()

    @staticmethod
    def questions_with_options(db: Session, exam_id: str) -> tuple[list[PreguntaExamen], dict[str, list[OpcionPregunta]]]:
        questions = list(db.scalars(select(PreguntaExamen).where(PreguntaExamen.exam_id == exam_id)
                                    .order_by(PreguntaExamen.sort_order)).all())
        options: dict[str, list[OpcionPregunta]] = defaultdict(list)
        for (o,) in _in_chunks(db, lambda ids: select(OpcionPregunta).where(OpcionPregunta.question_id.in_(ids))
                               .order_by(OpcionPregunta.sort_order), [q.id for q in questions]):
            options[o.question_id].append(o)
        return questions, options

    @staticmethod
    def create_submission(db: Session, values: dict, graded_answers: list[dict]) -> None:
        db.add(EntregaExamen(**values))
        db.flush()
        for ga in graded_answers:
            answer_id = _new_id()
            db.add(RespuestaEntrega(id=answer_id, submission_id=values["id"], question_id=ga["questionId"],
                                    text_answer=ga["textAnswer"], points_awarded=ga["pointsAwarded"]))
            db.flush()
            db.add_all([OpcionMarcada(id=_new_id(), submission_answer_id=answer_id, option_id=o["optionId"],
                                      option_index=o["optionIndex"]) for o in ga["optionIds"]])
        db.flush()

    @staticmethod
    def submission_answers(db: Session, submission_id: str) -> list[RespuestaEntrega]:
        return list(db.scalars(select(RespuestaEntrega).where(RespuestaEntrega.submission_id == submission_id)).all())

    @staticmethod
    def selected_indexes(db: Session, answer_id: str) -> list[int]:
        return list(db.scalars(select(OpcionMarcada.option_index).where(
            OpcionMarcada.submission_answer_id == answer_id)).all())

    @staticmethod
    def question_points(db: Session, exam_id: str) -> dict[str, int]:
        return {qid: pts for qid, pts in db.execute(
            select(PreguntaExamen.id, PreguntaExamen.points).where(PreguntaExamen.exam_id == exam_id)).all()}

    @staticmethod
    def set_answer_points(db: Session, answer_id: str, points: int) -> None:
        db.execute(update(RespuestaEntrega).where(RespuestaEntrega.id == answer_id).values(points_awarded=points))


__all__ = ["PostulacionRepository", "entrega_salida", "respuesta_salida"]
