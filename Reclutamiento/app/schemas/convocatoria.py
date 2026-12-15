"""Formato de salida de convocatorias, exámenes y plantillas: mismo JSON que Node.

Como en Node, los campos opcionales sin valor no se envían (undefined en JSON).
"""
import json

from Reclutamiento.app.core.http import iso
from Reclutamiento.app.models import (
    Convocatoria,
    Examen,
    OpcionPregunta,
    PlantillaConvocatoria,
    PreguntaExamen,
    RequisitoMedicion,
)
from Reclutamiento.app.services.reglas import DEFAULT_BASE_STAGES


def _put(data: dict, key: str, value) -> None:
    if value:
        data[key] = value


def pregunta_salida(q: PreguntaExamen, opciones: list[OpcionPregunta], include_correct: bool) -> dict:
    data = {"id": q.id, "text": q.text, "type": q.type or "open_text", "points": q.points}
    labels = [o.label for o in opciones]
    if labels:
        data["options"] = labels
        if include_correct:
            data["correctOptionIndexes"] = [i for i, o in enumerate(opciones) if o.is_correct]
    return data


def examen_salida(ex: Examen, preguntas: list[dict]) -> dict:
    data = {"id": ex.id, "title": ex.title}
    _put(data, "description", ex.description)
    data["isEnabled"] = bool(ex.is_enabled)
    data["questions"] = preguntas
    return data


def medicion_salida(m: RequisitoMedicion) -> dict:
    data = {"id": m.id, "vacancyId": m.vacancy_id, "skillName": m.skill_name, "category": m.category or "tecnica"}
    _put(data, "description", m.description)
    data["minScoreExpected"] = m.min_score_expected
    data["isMandatory"] = bool(m.is_mandatory)
    return data


def convocatoria_salida(v: Convocatoria, hijos: dict, examenes: list[dict]) -> dict:
    data = {
        "id": v.id,
        "title": v.title,
        "area": v.area,
        "location": v.location,
        "workType": v.work_type or "Híbrido",
        "contractType": v.contract_type or "Tiempo Completo",
        "description": v.description,
        "aboutCompany": v.about_company,
    }
    _put(data, "aboutCompanyImage", v.about_company_image)
    data["examAccessMode"] = "admin_enabled_only" if v.exam_access_mode == "admin_enabled_only" else "all_first_stage"
    data["status"] = v.status or "activa"
    data["companyName"] = v.company_name
    _put(data, "companyLogo", v.company_logo)
    data.update({
        "createdAt": iso(v.created_at),
        "updatedAt": iso(v.updated_at),
        "requirements": [r.text for r in hijos["requisitos"]],
        "benefits": [b.text for b in hijos["beneficios"]],
        "selectionProcess": [s.name for s in hijos["etapas"]],
        "requiredDocuments": [{"id": d.id, "name": d.name, "isMandatory": bool(d.is_mandatory)}
                              for d in hijos["documentos"]],
        "measurementRequirements": [medicion_salida(m) for m in hijos["mediciones"]],
        "exams": examenes,
    })
    return data


def _json_list(text: str | None, default=None):
    try:
        value = json.loads(text) if text else None
    except json.JSONDecodeError:
        value = None
    # Igual que Node (row.x || default): una lista vacía se respeta, solo null usa el valor por defecto.
    if value is None:
        return default if default is not None else []
    return value


def plantilla_salida(t: PlantillaConvocatoria) -> dict:
    data = {"id": t.id, "name": t.name, "title": t.title}
    _put(data, "companyName", t.company_name)
    data.update({
        "area": t.area,
        "location": t.location,
        "workType": t.work_type or "Híbrido",
        "contractType": t.contract_type or "Tiempo Completo",
        "description": t.description,
        "requirements": _json_list(t.requirements),
        "selectionProcess": _json_list(t.selection_process, list(DEFAULT_BASE_STAGES)),
    })
    _put(data, "aboutCompany", t.about_company)
    _put(data, "aboutCompanyImage", t.about_company_image)
    data.update({
        "benefits": _json_list(t.benefits),
        "measurementRequirements": _json_list(t.measurement_requirements),
        "requiredDocuments": _json_list(t.required_documents),
        "createdAt": iso(t.created_at),
    })
    return data
