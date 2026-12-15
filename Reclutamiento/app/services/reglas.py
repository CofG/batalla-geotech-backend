"""Reglas de negocio compartidas (equivale a backend/services/recruitmentRules.ts)."""
from Reclutamiento.app.core.errors import AppError
from Reclutamiento.app.schemas.auth import UsuarioSesion

VALID_APPLICATION_STATUSES = ["Postulado", "En Revisión", "Preseleccionado", "Entrevistado", "Contratado", "Descartado"]
VALID_VACANCY_STATUSES = ["activa", "borrador", "cerrada"]
DEFAULT_BASE_STAGES = ["Postulación en plataforma", "Revisión de CV y Récord de Notas"]
VALID_QUESTION_TYPES = ["single_choice", "multiple_choice", "open_text"]
EXAM_ACCESS_MODES = ("all_first_stage", "admin_enabled_only")


def is_staff(user: UsuarioSesion | None) -> bool:
    return bool(user and user.role in ("company", "admin"))


def strings(value) -> list[str]:
    """Lista de textos limpios (sin vacíos). Ignora elementos que no son texto."""
    if not isinstance(value, list):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()]


def resolve_protected_stages(raw, enforce_base_count: bool) -> list[str] | None:
    """Protege las 2 etapas base de la convocatoria al editar el proceso de selección."""
    if not isinstance(raw, list):
        return None
    cleaned = strings(raw)
    if enforce_base_count and len(cleaned) < 2:
        raise AppError(400, "Las 2 primeras etapas base de la convocatoria no pueden eliminarse.")
    return cleaned if len(cleaned) >= 2 else list(DEFAULT_BASE_STAGES)


def to_int(value, default: int) -> int:
    """Número entero como lo guardaba Node (Number(x), y SQL Server trunca los decimales)."""
    if value is None or value == "" or isinstance(value, bool):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def assert_text_limits(payload: dict) -> None:
    """Límites de largo para los textos de una convocatoria/plantilla (evita abusos)."""
    limits = [
        ("title", 200, "El título"),
        ("name", 200, "El nombre de la plantilla"),
        ("area", 200, "El área"),
        ("location", 200, "La ubicación"),
        ("companyName", 200, "El nombre de la empresa"),
        ("description", 20000, "La descripción"),
        ("aboutCompany", 10000, 'El texto "Sobre la empresa"'),
    ]
    for key, maximum, label in limits:
        value = payload.get(key)
        if isinstance(value, str) and len(value) > maximum:
            raise AppError(400, f"{label} supera el máximo de {maximum} caracteres.")
    lists = [
        ("requirements", 100, "requisitos"),
        ("benefits", 100, "beneficios"),
        ("selectionProcess", 30, "etapas"),
        ("requiredDocuments", 30, "documentos requeridos"),
        ("measurementRequirements", 100, "habilidades a medir"),
        ("exams", 30, "exámenes"),
    ]
    for key, maximum, label in lists:
        value = payload.get(key)
        if isinstance(value, list) and len(value) > maximum:
            raise AppError(400, f"Se permiten como máximo {maximum} {label}.")
    if "status" in payload and payload["status"] not in VALID_VACANCY_STATUSES:
        raise AppError(400, "Estado de convocatoria inválido.")
