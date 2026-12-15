"""Postulaciones, documentos y evaluaciones rendidas (equivale a la parte de postulaciones de
backend/services/recruitmentService.ts y recruitmentRules.ts). Mismos mensajes y reglas que Node."""
import json
import math
import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from Reclutamiento.app.core.archivos import decode_stored_file, validate_document_file
from Reclutamiento.app.core.errors import AppError, handle_db_error
from Reclutamiento.app.core.http import now_utc
from Reclutamiento.app.models import DocumentoPostulacion, EntregaExamen
from Reclutamiento.app.repositories.audit_repository import AuditRepository
from Reclutamiento.app.repositories.auth_repository import AuthRepository
from Reclutamiento.app.repositories.convocatoria_repository import ConvocatoriaRepository
from Reclutamiento.app.repositories.postulacion_repository import PostulacionRepository as Repo, respuesta_salida
from Reclutamiento.app.schemas.auth import UsuarioSesion, perfil_salida
from Reclutamiento.app.services import email_service, pruebas_estandar
from Reclutamiento.app.services.auth_service import validate_adult_birth_date
from Reclutamiento.app.services.reglas import VALID_APPLICATION_STATUSES, is_staff

MAX_DOCUMENTS_PER_APPLICATION = 20
DOC_REVIEW_STATUSES = ("Pendiente de revisión", "Aprobado", "Rechazado")
DISABILITY_DECLARED = "Con discapacidad declarada"


# ---------- Utilidades con la misma semántica que JavaScript ----------

def js_round(x: float) -> int:
    """Math.round de JS (las mitades suben: 2.5 -> 3)."""
    return math.floor(x + 0.5)


def js_number(value) -> float:
    """Number(x) de JS; NaN si no es convertible."""
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0.0
        try:
            return float(text)
        except ValueError:
            return math.nan
    return math.nan


def js_truthy(value) -> bool:
    if isinstance(value, float) and math.isnan(value):
        return False
    if isinstance(value, (list, dict)):
        return True
    return bool(value)


def js_string(value) -> str:
    if value is None or value is False or value == "" or value == 0:
        return ""  # String(x || '')
    if value is True:
        return "true"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (list, dict)):
        return json.dumps(value)
    return str(value)


def _clean(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _int_like(value):
    """Número entero como lo acepta Number.isInteger (1.0 cuenta como 1)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


# ---------- Reglas (recruitmentRules.ts) ----------

def stage_index_for_status(status: str, total: int, fallback: int = 0) -> int:
    max_idx = max(0, total - 1)
    return {
        "Postulado": 0,
        "En Revisión": min(1, max_idx),
        "Preseleccionado": min(2, max_idx),
        "Entrevistado": min(3, max_idx),
        "Contratado": max_idx,
    }.get(status, fallback)


def status_for_stage_index(idx: int, total: int) -> str:
    max_idx = max(0, total - 1)
    if idx <= 0:
        return "Postulado"
    if total >= 2 and idx >= max_idx:
        return "Contratado"
    if idx == 1:
        return "En Revisión"
    if idx == 2:
        return "Preseleccionado"
    return "Entrevistado"


def calculate_match_score(requirements, answers: list[dict]) -> int:
    if not requirements:
        return 100
    total_weight = 0
    earned = 0.0
    for req in requirements:
        weight = 2 if req.is_mandatory else 1
        total_weight += weight
        ans = next((a for a in answers if a["requirementId"] == req.id), None)
        score = max(0.0, min(5.0, js_number(ans["score"] if ans else 0)))
        expected = max(1.0, min(5.0, js_number(req.min_score_expected or 1)))
        earned += min(1.0, score / expected) * weight
    return js_round(earned / max(1, total_weight) * 100)


def grade_exam(questions, options_by_q, input_answers: list, warnings_input, auto_input) -> dict:
    warnings = js_number(warnings_input)
    warnings = 0 if math.isnan(warnings) else max(0.0, min(10.0, warnings))
    warnings = int(warnings) if float(warnings).is_integer() else warnings
    auto = js_truthy(auto_input) or warnings >= 3
    total = maximum = 0
    manual = False
    graded = []
    for q in questions:
        maximum += q.points
        ans = next((a for a in input_answers if isinstance(a, dict) and a.get("questionId") == q.id), None)
        opts = options_by_q.get(q.id, [])
        if q.type == "open_text":
            manual = True
            graded.append({"questionId": q.id, "selectedOptionIndexes": [],
                           "textAnswer": _clean(ans.get("textAnswer") if ans else None)[:10000],
                           "pointsAwarded": 0, "optionIds": []})
            continue
        raw = ans.get("selectedOptionIndexes") if ans else None
        selected = sorted({i for i in (_int_like(v) for v in (raw if isinstance(raw, list) else []))
                           if i is not None and 0 <= i < len(opts)})
        correct = [i for i, o in enumerate(opts) if o.is_correct]
        points = 0
        if pruebas_estandar.es_estandar(q.exam_id):
            points = pruebas_estandar.puntos(q.exam_id, q.id, selected)
        elif q.type == "single_choice":
            if len(selected) == 1 and selected[0] in correct:
                points = q.points
        elif q.type == "multiple_choice" and correct:
            right = len([i for i in selected if i in correct])
            wrong = len(selected) - right
            points = js_round(max(0, (right - wrong) / len(correct)) * q.points)
        total += points
        graded.append({"questionId": q.id, "selectedOptionIndexes": selected, "textAnswer": None,
                       "pointsAwarded": points,
                       "optionIds": [{"optionId": opts[i].id if i < len(opts) else None, "optionIndex": i}
                                     for i in selected]})
    return {"totalScore": total, "maxScore": maximum, "needsManualReview": manual, "warningsCount": warnings,
            "autoSubmittedByWarnings": auto, "gradedAnswers": graded}


def _actor(user: UsuarioSesion | None) -> dict | None:
    return {"id": user.id, "email": user.email} if user else None


def _without_notes(app: dict) -> dict:
    """Vista del postulante: sin notas internas ni resultados de las pruebas estándar."""
    data = {k: v for k, v in app.items() if k != "notes"}
    if isinstance(data.get("examSubmissions"), list):
        data["examSubmissions"] = [pruebas_estandar.ocultar_resultado(s) for s in data["examSubmissions"]]
    return data


def _profile_complete(p: dict | None) -> bool:
    if not p:
        return False
    keys = ("firstName", "lastName", "email", "phone", "gender", "birthDate", "cityResidence", "disabilityDeclaration")
    if not all(_clean(p.get(k)) for k in keys):
        return False
    if p.get("disabilityDeclaration") == DISABILITY_DECLARED:
        return bool(_clean(p.get("disabilityDetails")))
    return True


def _candidate_contact(db: Session, candidate_id: str):
    user = AuthRepository.get_by_id(db, candidate_id)
    return (user.email, user.full_name) if user else None


def _run(db: Session, context: str, fallback: str, fn):
    try:
        result = fn()
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise handle_db_error(context, exc, fallback) from exc


class PostulacionService:
    # ---------- Postulaciones ----------

    @staticmethod
    def list_applications(db: Session, user: UsuarioSesion, vacancy_id, limit, offset) -> list[dict]:
        try:
            staff = is_staff(user)
            apps = Repo.hydrate(db, Repo.list_applications(db, staff, user.id, vacancy_id, limit, offset))
            # Las notas internas de RR. HH. nunca se envían al postulante.
            return apps if staff else [_without_notes(a) for a in apps]
        except Exception as exc:
            raise handle_db_error("listApplications", exc, "No se pudieron cargar las postulaciones.") from exc

    @staticmethod
    def create_application(db: Session, user: UsuarioSesion, payload: dict) -> dict:
        vacancy_id = payload.get("vacancyId")
        if not js_truthy(vacancy_id):
            raise AppError(400, "Debes seleccionar una convocatoria.")
        vacancy_id = js_string(vacancy_id)
        cp = payload.get("candidateProfile") if isinstance(payload.get("candidateProfile"), dict) else {}

        def work():
            vac = ConvocatoriaRepository.get_vacancy(db, vacancy_id)
            if not vac:
                raise AppError(404, "La convocatoria no existe.")
            if vac.status != "activa":
                raise AppError(400, "Esta convocatoria ya no acepta nuevas postulaciones.")
            if Repo.find_by_vacancy_and_candidate(db, vacancy_id, user.id):
                raise AppError(409, "Ya enviaste una postulación para esta convocatoria.")

            base = perfil_salida(AuthRepository.get_profile(db, user.id))
            if not _profile_complete(base):
                raise AppError(400, "Debes completar tu perfil de postulante antes de enviar una postulación.")
            age_error = validate_adult_birth_date((_clean(cp.get("birthDate")) or base["birthDate"] or "").strip())
            if age_error:
                raise AppError(400, age_error)

            # Autoevaluación: solo habilidades de la convocatoria (una por habilidad); el nombre sale de la BD.
            reqs = Repo.measurement_requirements(db, vacancy_id)
            req_by_id = {r.id: r for r in reqs}
            seen: set[str] = set()
            answers = []
            for a in payload.get("answers") if isinstance(payload.get("answers"), list) else []:
                if not isinstance(a, dict) or not isinstance(a.get("requirementId"), str):
                    continue
                rid = a["requirementId"]
                if rid not in req_by_id or rid in seen:
                    continue
                seen.add(rid)
                score = js_number(a.get("score"))
                score = 0 if math.isnan(score) else score
                answers.append({"requirementId": rid, "skillName": req_by_id[rid].skill_name,
                                "score": max(0, min(5, js_round(score)))})
            match_score = calculate_match_score(reqs, answers)

            raw_docs = payload.get("uploadedDocuments")
            if not isinstance(raw_docs, list):
                raw_docs = cp.get("uploadedDocuments") if isinstance(cp.get("uploadedDocuments"), list) else []
            if len(raw_docs) > MAX_DOCUMENTS_PER_APPLICATION:
                raise AppError(400, "Se adjuntaron demasiados documentos.")

            # Documentos: se valida tipo y tamaño REAL de cada archivo en el servidor.
            required = Repo.required_documents(db, vacancy_id)
            required_by_id = {d.id: d for d in required}
            seen_docs: set[str] = set()
            docs = []
            for d in raw_docs:
                if not isinstance(d, dict):
                    continue
                document_id = js_string(d.get("documentId")).strip()[:200]
                if not document_id or document_id in seen_docs:
                    continue
                seen_docs.add(document_id)
                file_url, file_name = validate_document_file(d.get("fileName"), d.get("fileUrl"))
                req_doc = required_by_id.get(document_id)
                docs.append({
                    "documentId": document_id,
                    "documentName": (req_doc.name if req_doc else (d.get("documentName") or document_id))[:200],
                    "fileName": file_name, "fileUrl": file_url,
                    "fileSize": js_string(d.get("fileSize") or "PDF")[:30],
                })
            missing = [r.name for r in required if r.is_mandatory and r.id not in seen_docs]
            if missing:
                raise AppError(400, f"Falta adjuntar documentos obligatorios: {', '.join(missing)}.")

            merged = dict(base)
            merged["firstName"] = _clean(cp.get("firstName")) or base["firstName"]
            merged["lastName"] = _clean(cp.get("lastName")) or base["lastName"]
            merged["phone"] = _clean(cp.get("phone")) or base["phone"]
            merged["gender"] = cp.get("gender") or base["gender"]
            merged["birthDate"] = _clean(cp.get("birthDate")) or base["birthDate"]
            merged["cityResidence"] = _clean(cp.get("cityResidence")) or base["cityResidence"]
            merged["disabilityDeclaration"] = cp.get("disabilityDeclaration") or base["disabilityDeclaration"]
            if cp.get("disabilityDeclaration") == DISABILITY_DECLARED:
                details = _clean(cp.get("disabilityDetails")) or base.get("disabilityDetails")
            elif cp.get("disabilityDeclaration"):
                details = None
            else:
                details = base.get("disabilityDetails")
            merged.pop("disabilityDetails", None)
            ordered = {k: merged[k] for k in ("id", "userId", "firstName", "lastName", "email", "phone", "gender",
                                              "birthDate", "cityResidence", "disabilityDeclaration")}
            if details:
                ordered["disabilityDetails"] = details
            ordered["isComplete"] = True
            # En la "foto" del perfil no se guardan enlaces de archivos (solo nombres).
            snapshot = dict(ordered)
            for key in ("cvFileName", "cvFileSize", "academicRecordFileName", "academicRecordSize"):
                if key in cp:
                    snapshot[key] = cp[key]

            app = Repo.create_application(
                db, user.id,
                profile_update=dict(
                    first_name=ordered["firstName"], last_name=ordered["lastName"], phone=ordered["phone"],
                    gender=ordered["gender"], birth_date=ordered["birthDate"],
                    city_residence=ordered["cityResidence"], disability_declaration=ordered["disabilityDeclaration"],
                    disability_details=details or None, is_complete=True, updated_at=now_utc()),
                app_values=dict(
                    id=str(uuid.uuid4()), vacancy_id=vacancy_id, candidate_id=user.id,
                    candidate_profile_snapshot=json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
                    current_stage_index=0, status="Postulado", match_score_percentage=match_score),
                answers=answers, documents=docs)
            name = f"{ordered['firstName']} {ordered['lastName']}".strip() or user.full_name
            return app.id, name, vac.title

        app_id, name, title = _run(db, "createApplication", "No se pudo enviar tu postulación.", work)
        email_service.in_background(email_service.send_application_received_email, user.email, name, title)
        try:
            return _without_notes(Repo.hydrate(db, [Repo.get(db, app_id)])[0])
        except Exception as exc:
            raise handle_db_error("createApplication", exc, "No se pudo enviar tu postulación.") from exc

    @staticmethod
    def update_stage_or_status(db: Session, application_id: str, payload: dict, actor: UsuarioSesion) -> dict:
        notes_given = "notes" in payload
        notes = payload.get("notes")
        if isinstance(notes, str) and len(notes) > 5000:
            raise AppError(400, "Las notas no pueden superar 5000 caracteres.")
        stage_input = payload.get("currentStageIndex")
        stage_given = isinstance(stage_input, (int, float)) and not isinstance(stage_input, bool)
        status_given = "status" in payload

        def work():
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            total = max(2, Repo.count_stages(db, app.vacancy_id))
            max_idx = total - 1
            old_status, old_stage = app.status or "Postulado", app.current_stage_index
            next_status, next_stage = old_status, old_stage
            if stage_given and not status_given:
                next_stage = int(max(0, min(max_idx, stage_input)))
                if next_status != "Descartado":
                    next_status = status_for_stage_index(next_stage, total)
            elif status_given:
                if payload["status"] not in VALID_APPLICATION_STATUSES:
                    raise AppError(400, "Estado de postulación inválido.")
                next_status = payload["status"]
                next_stage = int(max(0, min(max_idx, stage_input))) if stage_given else \
                    stage_index_for_status(next_status, total, old_stage)
            app.status = next_status
            app.current_stage_index = next_stage
            if notes_given:
                app.notes = notes if notes is None or isinstance(notes, str) else str(notes)
            app.updated_at = now_utc()
            db.flush()
            return app.candidate_id, app.vacancy_id, old_status, old_stage, next_status, next_stage

        candidate_id, vacancy_id, old_status, old_stage, next_status, next_stage = _run(
            db, "updateApplicationStageOrStatus", "No se pudo actualizar la etapa o estado de la postulación.", work)
        if next_status != old_status or next_stage != old_stage:
            AuditRepository.record("application.stage_changed", "application", application_id, _actor(actor),
                                   {"from": {"status": old_status, "stage": old_stage},
                                    "to": {"status": next_status, "stage": next_stage}})
        if next_status != old_status and email_service.is_email_configured():
            contact = _candidate_contact(db, candidate_id)
            vac = ConvocatoriaRepository.get_vacancy(db, vacancy_id)
            if contact and vac:
                email_service.in_background(email_service.send_application_status_email,
                                            contact[0], contact[1], vac.title, next_status)
        return PostulacionService._hydrated(db, application_id, "updateApplicationStageOrStatus",
                                            "No se pudo actualizar la etapa o estado de la postulación.")

    @staticmethod
    def delete_application(db: Session, application_id: str, user: UsuarioSesion) -> None:
        def work():
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            if not is_staff(user):
                if app.candidate_id != user.id:
                    raise AppError(403, "No tienes permiso para eliminar esta postulación.")
                if app.status != "Postulado":
                    raise AppError(400, "Solo puedes retirar tu postulación mientras se encuentre en estado Postulado.")
            details = {"vacancyId": app.vacancy_id, "candidateId": app.candidate_id}
            Repo.delete_application(db, application_id)
            return details

        details = _run(db, "deleteApplication", "No se pudo eliminar la postulación.", work)
        AuditRepository.record("application.deleted_by_staff" if is_staff(user) else "application.withdrawn",
                               "application", application_id, _actor(user), details)

    @staticmethod
    def _hydrated(db: Session, application_id: str, context: str, fallback: str) -> dict:
        try:
            return Repo.hydrate(db, [Repo.get(db, application_id)])[0]
        except Exception as exc:
            raise handle_db_error(context, exc, fallback) from exc

    # ---------- Documentos ----------

    @staticmethod
    def review_document(db: Session, application_id: str, document_id: str, reviewer: UsuarioSesion,
                        payload: dict) -> dict:
        status = payload.get("status")
        if status not in DOC_REVIEW_STATUSES:
            raise AppError(400, "Estado de revisión documental inválido.")
        comment = _clean(payload.get("comentarioRechazo"))
        if status == "Rechazado" and not comment:
            raise AppError(400, "Debes ingresar un comentario obligatorio explicando el motivo del rechazo.")
        if len(comment) > 1000:
            raise AppError(400, "El comentario no puede superar 1000 caracteres.")
        fallback = "No se pudo registrar la revisión del documento."

        def work():
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            doc = Repo.get_document_meta(db, application_id, document_id)
            if not doc:
                raise AppError(404, "El documento no fue encontrado en este expediente.")
            db.execute(update(DocumentoPostulacion).where(DocumentoPostulacion.id == doc.id).values(
                status=status, comentario_rechazo=comment if status == "Rechazado" else None,
                reviewed_by_user_id=reviewer.id, updated_at=now_utc()))
            return doc.id, doc.document_name, app.candidate_id, app.vacancy_id

        doc_pk, doc_name, candidate_id, vacancy_id = _run(db, "reviewApplicationDocument", fallback, work)
        details = {"applicationId": application_id, "documentId": document_id, "status": status}
        if comment:
            details["comment"] = comment
        AuditRepository.record("document.reviewed", "application_document", doc_pk, _actor(reviewer), details)
        if status == "Rechazado" and email_service.is_email_configured():
            contact = _candidate_contact(db, candidate_id)
            vac = ConvocatoriaRepository.get_vacancy(db, vacancy_id)
            if contact and vac:
                email_service.in_background(email_service.send_document_rejected_email,
                                            contact[0], contact[1], vac.title, doc_name, comment)
        return PostulacionService._hydrated(db, application_id, "reviewApplicationDocument", fallback)

    @staticmethod
    def resubmit_document(db: Session, application_id: str, document_id: str, user: UsuarioSesion,
                          payload: dict) -> dict:
        if not _clean(payload.get("fileName")) or not _clean(payload.get("fileUrl")):
            raise AppError(400, "Debes adjuntar el nuevo archivo para subsanar el documento.")
        fallback = "No se pudo subir la subsanación del documento."

        def work():
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            if app.candidate_id != user.id and not is_staff(user):
                raise AppError(403, "No tienes permiso para modificar este documento.")
            if app.status == "Descartado":
                raise AppError(403, "Tu postulación ha sido descartada. Ya no puedes subir ni subsanar documentos.")
            file_url, file_name = validate_document_file(payload.get("fileName"), payload.get("fileUrl"))
            if file_url == "#":
                raise AppError(400, "Debes adjuntar el nuevo archivo para subsanar el documento.")
            file_size = js_string(payload.get("fileSize") or "PDF")[:30]
            now = now_utc()
            doc = Repo.get_document(db, application_id, document_id)
            if doc:
                doc.file_name, doc.file_size, doc.file_url = file_name, file_size, file_url
                doc.storage_provider, doc.status, doc.comentario_rechazo = "local", "Pendiente de revisión", None
                doc.resubmitted_at = doc.updated_at = now
            else:
                # Solo se pueden agregar documentos que la convocatoria realmente solicita.
                req = next((d for d in Repo.required_documents(db, app.vacancy_id) if d.id == document_id), None)
                if not req:
                    raise AppError(404, "Ese documento no forma parte de esta convocatoria.")
                db.add(DocumentoPostulacion(
                    id=str(uuid.uuid4()), application_id=application_id, document_id=document_id,
                    document_name=req.name, file_name=file_name, file_size=file_size, file_url=file_url,
                    storage_provider="local", status="Pendiente de revisión", resubmitted_at=now))
            db.flush()

        _run(db, "resubmitApplicationDocument", fallback, work)
        app = PostulacionService._hydrated(db, application_id, "resubmitApplicationDocument", fallback)
        return app if is_staff(user) else _without_notes(app)

    @staticmethod
    def document_file(db: Session, application_id: str, document_id: str, user: UsuarioSesion):
        """(nombre, mime, bytes) o (nombre, None, None) si no hay vista previa."""
        try:
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            if app.candidate_id != user.id and not is_staff(user):
                raise AppError(403, "No tienes permiso para acceder a este documento.")
            doc = Repo.get_document(db, application_id, document_id)
            if not doc or not doc.file_url or doc.file_url == "#":
                raise AppError(404, "El archivo solicitado no está disponible.")
            if doc.file_url.startswith("data:"):
                decoded = decode_stored_file(doc.file_url)
                if not decoded:
                    raise AppError(400, "Formato de archivo inválido.")
                return doc.file_name, decoded[0], decoded[1]
            # Enlaces externos ya no se sirven ni se redirigen (evita phishing hacia RR. HH.).
            return doc.file_name, None, None
        except Exception as exc:
            raise handle_db_error("getApplicationDocumentFile", exc,
                                  "No se pudo recuperar el archivo del documento.") from exc

    # ---------- Evaluaciones ----------

    @staticmethod
    def submit_exam(db: Session, application_id: str, exam_id: str, user: UsuarioSesion, payload: dict) -> dict:
        def work():
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            if app.candidate_id != user.id and not is_staff(user):
                raise AppError(403, "No tienes permiso para rendir evaluaciones en esta postulación.")
            if app.status == "Descartado":
                raise AppError(403, "Tu postulación ha finalizado (Descartado). No puedes enviar evaluaciones.")
            vac = ConvocatoriaRepository.get_vacancy(db, app.vacancy_id)
            exam = Repo.find_exam(db, exam_id, app.vacancy_id)
            if not exam:
                raise AppError(404, "La evaluación no pertenece a esta convocatoria.")
            if vac and vac.exam_access_mode == "admin_enabled_only" and not exam.is_enabled:
                raise AppError(403, "Esta evaluación aún no está habilitada por RR. HH.")
            if Repo.find_submission(db, application_id, exam_id):
                raise AppError(409, "Ya enviaste tus respuestas para esta evaluación.")
            questions, options = Repo.questions_with_options(db, exam_id)
            graded = grade_exam(questions, options,
                                payload.get("answers") if isinstance(payload.get("answers"), list) else [],
                                payload.get("warningsCount"), payload.get("autoSubmittedByWarnings"))
            submission_id = str(uuid.uuid4())
            Repo.create_submission(db, dict(
                id=submission_id, application_id=application_id, exam_id=exam_id, exam_title=exam.title,
                total_score=graded["totalScore"], max_score=graded["maxScore"],
                needs_manual_review=graded["needsManualReview"], warnings_count=int(graded["warningsCount"]),
                auto_submitted_by_warnings=graded["autoSubmittedByWarnings"],
                graded_at=None if graded["needsManualReview"] else now_utc()), graded["gradedAnswers"])
            result = {
                "id": submission_id, "examId": exam_id, "examTitle": exam.title,
                "answers": [respuesta_salida(g["questionId"], g["selectedOptionIndexes"], g["textAnswer"],
                                             g["pointsAwarded"]) for g in graded["gradedAnswers"]],
                "totalScore": graded["totalScore"], "maxScore": graded["maxScore"],
                "needsManualReview": graded["needsManualReview"], "warningsCount": graded["warningsCount"],
                "autoSubmittedByWarnings": graded["autoSubmittedByWarnings"],
            }
            return result if is_staff(user) else pruebas_estandar.ocultar_resultado(result)

        return _run(db, "submitExam", "No se pudo enviar y calificar la evaluación.", work)

    @staticmethod
    def psychometric_results(db: Session, application_id: str) -> dict:
        """Resultado de Mini-IPIP y juicio situacional para RR. HH. (se calcula de las opciones marcadas)."""
        try:
            app = Repo.get(db, application_id)
            if not app:
                raise AppError(404, "La postulación no existe.")
            subs = Repo.hydrate(db, [app])[0].get("examSubmissions") or []
            ipip = next((s for s in subs if pruebas_estandar.tipo(s.get("examId")) == "ipip"), None)
            juicio = next((s for s in subs if pruebas_estandar.tipo(s.get("examId")) == "juicio"), None)
            return {
                "applicationId": application_id,
                "miniIpip": {"rendida": True, **pruebas_estandar.resultado_ipip(ipip["answers"])}
                if ipip else {"rendida": False},
                "juicioSituacional": {"rendida": True, **pruebas_estandar.resultado_juicio(juicio["answers"])}
                if juicio else {"rendida": False},
            }
        except Exception as exc:
            raise handle_db_error("getPsychometricResults", exc,
                                  "No se pudieron obtener los resultados de las pruebas.") from exc

    @staticmethod
    def grade_submission(db: Session, submission_id: str, scores: dict, actor: UsuarioSesion) -> dict:
        def work():
            sub = db.get(EntregaExamen, submission_id)
            if not sub:
                raise AppError(404, "No se encontró la entrega de evaluación.")
            max_points = Repo.question_points(db, sub.exam_id)
            total = 0
            answers = []
            for ans in Repo.submission_answers(db, submission_id):
                proposed = scores.get(ans.question_id)
                if isinstance(proposed, (int, float)) and not isinstance(proposed, bool) and math.isfinite(proposed):
                    points = max(0, min(max_points.get(ans.question_id, 0), js_round(proposed)))
                else:
                    points = ans.points_awarded
                total += points
                Repo.set_answer_points(db, ans.id, points)
                answers.append(respuesta_salida(ans.question_id, Repo.selected_indexes(db, ans.id),
                                                ans.text_answer, points))
            sub.total_score, sub.needs_manual_review, sub.graded_at = total, False, now_utc()
            db.flush()
            return {
                "id": sub.id, "examId": sub.exam_id, "examTitle": sub.exam_title, "answers": answers,
                "totalScore": total, "maxScore": sub.max_score, "needsManualReview": False,
                "warningsCount": sub.warnings_count, "autoSubmittedByWarnings": bool(sub.auto_submitted_by_warnings),
            }

        result = _run(db, "gradeSubmission", "No se pudo guardar la calificación.", work)
        AuditRepository.record("exam.graded", "exam_submission", submission_id, _actor(actor),
                               {"totalScore": result["totalScore"], "maxScore": result["maxScore"]})
        return result


__all__ = ["PostulacionService", "calculate_match_score", "grade_exam"]
