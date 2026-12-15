"""Convocatorias, plantillas y exámenes (equivale a la parte de convocatorias de
backend/services/recruitmentService.ts). Mismos mensajes y mismas reglas que Node."""
import json
import os
import uuid

from sqlalchemy.orm import Session

from Reclutamiento.app.core.errors import AppError, handle_db_error
from Reclutamiento.app.core.http import now_utc
from Reclutamiento.app.repositories.audit_repository import AuditRepository
from Reclutamiento.app.repositories.convocatoria_repository import ConvocatoriaRepository as Repo
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.schemas.convocatoria import plantilla_salida
from Reclutamiento.app.services.reglas import (
    DEFAULT_BASE_STAGES,
    EXAM_ACCESS_MODES,
    VALID_VACANCY_STATUSES,
    assert_text_limits,
    is_staff,
    resolve_protected_stages,
)

_FORMATO_INVALIDO = "El formato de la solicitud no es válido."


def _str(payload: dict, key: str) -> str | None:
    """Texto enviado (sin recortar) o None si no vino. Rechaza tipos que no son texto."""
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise AppError(400, _FORMATO_INVALIDO)
    return value


def _stripped(payload: dict, key: str) -> str:
    return (_str(payload, key) or "").strip()


def _list_or(payload: dict, key: str, default):
    value = payload.get(key)
    return value if isinstance(value, list) else default


def _dump(value) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _hide_questions(vacancy: dict, user: UsuarioSesion | None) -> dict:
    """Visitantes sin cuenta: se muestran los exámenes (título, cantidad) pero no las preguntas."""
    if user:
        return vacancy
    return {**vacancy, "exams": [{**ex, "questions": []} for ex in vacancy.get("exams", [])]}


def _commit_or_rollback(db: Session, context: str, fallback: str, fn):
    try:
        result = fn()
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        raise handle_db_error(context, exc, fallback) from exc


class ConvocatoriaService:
    # ---------- Convocatorias ----------

    @staticmethod
    def list_vacancies(db: Session, user: UsuarioSesion | None) -> list[dict]:
        try:
            staff = is_staff(user)
            rows = Repo.list_vacancies(db, only_active=not staff)
            return [_hide_questions(v, user) for v in Repo.hydrate(db, rows, staff)]
        except Exception as exc:
            raise handle_db_error("listVacancies", exc, "No se pudieron cargar las convocatorias.") from exc

    @staticmethod
    def get_vacancy(db: Session, vacancy_id: str, user: UsuarioSesion | None) -> dict:
        try:
            row = Repo.get_vacancy(db, vacancy_id)
            if not row:
                raise AppError(404, "La convocatoria solicitada no existe.")
            staff = is_staff(user)
            if not staff and row.status != "activa":
                raise AppError(403, "Esta convocatoria no está disponible públicamente.")
            return _hide_questions(Repo.hydrate(db, [row], staff)[0], user)
        except Exception as exc:
            raise handle_db_error("getVacancyById", exc, "No se pudo obtener el detalle de la convocatoria.") from exc

    @staticmethod
    def create_vacancy(db: Session, payload: dict, user: UsuarioSesion) -> dict:
        title, area, location = _stripped(payload, "title"), _stripped(payload, "area"), _stripped(payload, "location")
        if not title or not area or not location:
            raise AppError(400, "Título, área y ubicación son obligatorios.")
        assert_text_limits(payload)

        vacancy_id = _stripped(payload, "id") or str(uuid.uuid4())
        company = _stripped(payload, "companyName") or (os.getenv("VITE_COMPANY_NAME") or "").strip() or "BATALLA GEOTECH"
        raw_stages = payload.get("selectionProcess")
        stages = [s.strip() for s in raw_stages if isinstance(s, str) and s.strip()] \
            if isinstance(raw_stages, list) and len(raw_stages) >= 2 else list(DEFAULT_BASE_STAGES)
        if len(stages) < 2:
            stages = list(DEFAULT_BASE_STAGES)

        values = dict(
            id=vacancy_id, title=title, area=area, location=location,
            work_type=_str(payload, "workType") or "Híbrido",
            contract_type=_str(payload, "contractType") or "Tiempo Completo",
            description=_stripped(payload, "description"),
            about_company=_stripped(payload, "aboutCompany"),
            about_company_image=_str(payload, "aboutCompanyImage") or None,
            exam_access_mode="admin_enabled_only" if payload.get("examAccessMode") == "admin_enabled_only" else "all_first_stage",
            status=payload.get("status") or "activa",
            company_name=company,
            company_logo=_str(payload, "companyLogo") or None,
            created_by_user_id=user.id,
        )
        children = {key: _list_or(payload, key, []) for key in
                    ("requirements", "benefits", "requiredDocuments", "measurementRequirements", "exams")}
        _commit_or_rollback(db, "createVacancy", "No se pudo crear la convocatoria.",
                            lambda: Repo.insert_vacancy(db, values, children, stages))
        return ConvocatoriaService.get_vacancy(db, vacancy_id, user)

    @staticmethod
    def update_vacancy(db: Session, vacancy_id: str, payload: dict, user: UsuarioSesion) -> dict:
        assert_text_limits(payload)

        def work():
            existing = Repo.get_vacancy(db, vacancy_id, lock=True)
            if not existing:
                raise AppError(404, "La convocatoria no existe.")
            for key, column in (("title", "title"), ("area", "area"), ("location", "location"),
                                ("description", "description"), ("aboutCompany", "about_company"),
                                ("companyName", "company_name")):
                if key in payload:
                    setattr(existing, column, _stripped(payload, key))
            if _str(payload, "workType"):
                existing.work_type = payload["workType"]
            if _str(payload, "contractType"):
                existing.contract_type = payload["contractType"]
            if "aboutCompanyImage" in payload:
                existing.about_company_image = _str(payload, "aboutCompanyImage") or None
            if "companyLogo" in payload:
                existing.company_logo = _str(payload, "companyLogo") or None
            if payload.get("examAccessMode") in EXAM_ACCESS_MODES:
                existing.exam_access_mode = payload["examAccessMode"]
            if payload.get("status"):
                existing.status = payload["status"]
            existing.updated_at = now_utc()
            db.flush()
            stages = resolve_protected_stages(payload.get("selectionProcess"), True)
            Repo.replace_children(db, vacancy_id, payload, stages)

        _commit_or_rollback(db, "updateVacancy", "No se pudo actualizar la convocatoria.", work)
        return ConvocatoriaService.get_vacancy(db, vacancy_id, user)

    @staticmethod
    def update_vacancy_status(db: Session, vacancy_id: str, status, user: UsuarioSesion) -> dict:
        if status not in VALID_VACANCY_STATUSES:
            raise AppError(400, "Estado de convocatoria inválido.")
        return ConvocatoriaService.update_vacancy(db, vacancy_id, {"status": status}, user)

    @staticmethod
    def delete_vacancy(db: Session, vacancy_id: str, actor: UsuarioSesion | None, ip: str | None) -> None:
        def work():
            existing = Repo.get_vacancy(db, vacancy_id)
            title = existing.title if existing else None
            if not Repo.delete_vacancy(db, vacancy_id):
                raise AppError(404, "La convocatoria no existe.")
            return title

        title = _commit_or_rollback(db, "deleteVacancy", "No se pudo eliminar la convocatoria.", work)
        AuditRepository.record("vacancy.deleted", "vacancy", vacancy_id,
                               {"id": actor.id, "email": actor.email} if actor else None, {"title": title}, ip)

    # ---------- Exámenes de una convocatoria ----------

    @staticmethod
    def get_exams(db: Session, vacancy_id: str, user: UsuarioSesion | None) -> list[dict]:
        try:
            vac = Repo.get_vacancy(db, vacancy_id)
            if not vac:
                raise AppError(404, "La convocatoria no existe.")
            staff = is_staff(user)
            exams = Repo.hydrate_exams(db, [vacancy_id], staff).get(vacancy_id, [])
            if staff:
                return exams
            if not user:
                return [{**ex, "questions": []} for ex in exams]
            if vac.exam_access_mode == "admin_enabled_only":
                app = Repo.find_application(db, vacancy_id, user.id)
                if not app or app.status == "Descartado":
                    return []
                return [ex for ex in exams if ex.get("isEnabled")]
            return exams
        except Exception as exc:
            raise handle_db_error("getVacancyExams", exc, "No se pudieron obtener las evaluaciones.") from exc

    @staticmethod
    def replace_exams(db: Session, vacancy_id: str, exams: list, exam_access_mode) -> list[dict]:
        def work():
            vac = Repo.get_vacancy(db, vacancy_id, lock=True)
            if not vac:
                raise AppError(404, "La convocatoria no existe.")
            if exam_access_mode in EXAM_ACCESS_MODES:
                vac.exam_access_mode = exam_access_mode
                vac.updated_at = now_utc()
                db.flush()
            Repo.sync_exams(db, vacancy_id, exams)

        _commit_or_rollback(db, "replaceVacancyExams", "No se pudieron guardar las evaluaciones.", work)
        try:
            return Repo.hydrate_exams(db, [vacancy_id], True).get(vacancy_id, [])
        except Exception as exc:
            raise handle_db_error("replaceVacancyExams", exc, "No se pudieron guardar las evaluaciones.") from exc

    # ---------- Plantillas ----------

    @staticmethod
    def list_templates(db: Session) -> list[dict]:
        try:
            return [plantilla_salida(t) for t in Repo.list_templates(db)]
        except Exception as exc:
            raise handle_db_error("listTemplates", exc, "No se pudieron cargar las plantillas.") from exc

    @staticmethod
    def create_template(db: Session, payload: dict, user: UsuarioSesion) -> dict:
        name = _stripped(payload, "name")
        if not name:
            raise AppError(400, "El nombre de la plantilla es obligatorio.")
        assert_text_limits(payload)
        stages = payload.get("selectionProcess")
        values = dict(
            id=_stripped(payload, "id") or str(uuid.uuid4()),
            name=name,
            title=_stripped(payload, "title"),
            company_name=_stripped(payload, "companyName") or None,
            area=_stripped(payload, "area"),
            location=_stripped(payload, "location"),
            work_type=_str(payload, "workType") or "Híbrido",
            contract_type=_str(payload, "contractType") or "Tiempo Completo",
            description=_str(payload, "description") or "",
            requirements=_dump(_list_or(payload, "requirements", [])),
            selection_process=_dump(stages if isinstance(stages, list) and len(stages) >= 2 else list(DEFAULT_BASE_STAGES)),
            about_company=_str(payload, "aboutCompany") or None,
            about_company_image=_str(payload, "aboutCompanyImage") or None,
            benefits=_dump(_list_or(payload, "benefits", [])),
            measurement_requirements=_dump(_list_or(payload, "measurementRequirements", [])),
            required_documents=_dump(_list_or(payload, "requiredDocuments", [])),
            created_by_user_id=user.id,
        )
        tpl = _commit_or_rollback(db, "createTemplate", "No se pudo guardar la plantilla.",
                                  lambda: Repo.insert_template(db, values))
        db.refresh(tpl)
        return plantilla_salida(tpl)

    @staticmethod
    def update_template(db: Session, template_id: str, payload: dict) -> dict:
        assert_text_limits(payload)

        def work():
            tpl = Repo.get_template(db, template_id)
            if not tpl:
                raise AppError(404, "La plantilla no existe.")
            values = {}
            for key, column in (("name", "name"), ("title", "title"), ("area", "area"), ("location", "location")):
                if key in payload:
                    values[column] = _stripped(payload, key)
            for key, column in (("companyName", "company_name"), ("aboutCompany", "about_company"),
                                ("aboutCompanyImage", "about_company_image")):
                if key in payload:
                    values[column] = _str(payload, key) or None
            if "description" in payload:
                values["description"] = _str(payload, "description") or ""
            if _str(payload, "workType"):
                values["work_type"] = payload["workType"]
            if _str(payload, "contractType"):
                values["contract_type"] = payload["contractType"]
            for key, column in (("requirements", "requirements"), ("selectionProcess", "selection_process"),
                                ("benefits", "benefits"), ("measurementRequirements", "measurement_requirements"),
                                ("requiredDocuments", "required_documents")):
                if payload.get(key) is not None:  # igual que ?? en Node
                    values[column] = _dump(payload[key])
            return Repo.update_template(db, tpl, values)

        tpl = _commit_or_rollback(db, "updateTemplate", "No se pudo actualizar la plantilla.", work)
        db.refresh(tpl)
        return plantilla_salida(tpl)

    @staticmethod
    def delete_template(db: Session, template_id: str) -> None:
        def work():
            if not Repo.delete_template(db, template_id):
                raise AppError(404, "La plantilla no existe.")

        _commit_or_rollback(db, "deleteTemplate", "No se pudo eliminar la plantilla.", work)


__all__ = ["ConvocatoriaService"]
