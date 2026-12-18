# Vacantes: listar, crear, editar y eliminar.
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.core.config import COMPANY_NAME
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.models.vacante import (
    RequisitoMedicion, Vacante, VacanteBeneficio, VacanteDocumento, VacanteEtapa, VacanteRequisito,
)
from Reclutamiento.app.repositories.postulacion_repository import PostulacionRepository
from Reclutamiento.app.repositories.vacante_repository import VacanteRepository
from Reclutamiento.app.schemas.vacante import VacanteEntrada
from Reclutamiento.app.services import almacenamiento

ETAPAS_BASE = ["Postulación en plataforma", "Revisión de CV y Récord de Notas"]
ESTADOS = ("activa", "borrador", "cerrada")
MODOS_EXAMEN = ("all_first_stage", "admin_enabled_only")
LISTAS = ("requirements", "benefits", "requiredDocuments", "measurementRequirements", "exams")


def es_staff(usuario: UsuarioSesion | None) -> bool:
    return bool(usuario) and usuario.role == "admin"


def limpiar(textos: list[str]) -> list[str]:
    return [t.strip() for t in textos if t and t.strip()]


def armar_vacantes(db: Session, filas: list[Vacante], con_respuestas: bool) -> list[dict]:
    """Vacantes con sus listas y exámenes."""
    if not filas:
        return []
    h = VacanteRepository.get_hijos(db, [v.id for v in filas])

    def pregunta(p) -> dict:
        opciones = h["opciones"].get(p.id, [])
        d = {"id": p.id, "text": p.text, "type": p.type or "open_text", "points": p.points}
        if p.trait:
            d["trait"] = p.trait
        if opciones:
            d["options"] = [o.label for o in opciones]
            if con_respuestas:  # solo admin
                d["correctOptionIndexes"] = [i for i, o in enumerate(opciones) if o.is_correct]
                # Clave de Juicio Situacional
                if any(o.best_points is not None for o in opciones):
                    d["bestPoints"] = {i: o.best_points or 0 for i, o in enumerate(opciones)}
                    d["worstPoints"] = {i: o.worst_points or 0 for i, o in enumerate(opciones)}
        return d

    return [{
        "id": v.id, "title": v.title, "area": v.area, "location": v.location,
        "workType": v.work_type or "Híbrido", "contractType": v.contract_type or "Tiempo Completo",
        "description": v.description, "aboutCompany": v.about_company, "aboutCompanyImage": v.about_company_image,
        "examAccessMode": "admin_enabled_only" if v.exam_access_mode == "admin_enabled_only" else "all_first_stage",
        "status": v.status or "activa", "companyName": v.company_name, "companyLogo": v.company_logo,
        "createdAt": v.created_at.isoformat(), "updatedAt": v.updated_at.isoformat(),
        "requirements": [r.text for r in h["requisitos"].get(v.id, [])],
        "benefits": [b.text for b in h["beneficios"].get(v.id, [])],
        "selectionProcess": [e.name for e in h["etapas"].get(v.id, [])],
        "requiredDocuments": [{"id": d.id, "name": d.name, "isMandatory": d.is_mandatory} for d in h["documentos"].get(v.id, [])],
        "measurementRequirements": [{
            "id": m.id, "vacancyId": m.vacancy_id, "skillName": m.skill_name, "category": m.category or "tecnica",
            "description": m.description, "minScoreExpected": m.min_score_expected, "isMandatory": m.is_mandatory,
        } for m in h["mediciones"].get(v.id, [])],
        "exams": [{
            "id": e.id, "title": e.title, "description": e.description, "isEnabled": e.is_enabled,
            "examCategory": e.category,
            "questions": [pregunta(p) for p in h["preguntas"].get(e.id, [])],
        } for e in h["examenes"].get(v.id, [])],
    } for v in filas]


def guardar_hijos(db: Session, vacancy_id: str, datos: VacanteEntrada, etapas: list[str] | None) -> None:
    """Solo cambia las listas enviadas."""
    if datos.requirements is not None:
        VacanteRepository.reemplazar_lista(db, VacanteRequisito, vacancy_id, [{"text": t} for t in limpiar(datos.requirements)])
    if datos.benefits is not None:
        VacanteRepository.reemplazar_lista(db, VacanteBeneficio, vacancy_id, [{"text": t} for t in limpiar(datos.benefits)])
    if etapas is not None:
        VacanteRepository.reemplazar_lista(db, VacanteEtapa, vacancy_id, [{"name": n, "is_base_stage": i < 2} for i, n in enumerate(etapas)])
    if datos.requiredDocuments is not None:
        VacanteRepository.reemplazar_lista(db, VacanteDocumento, vacancy_id, [
            {"id": d.id, "name": d.name.strip(), "is_mandatory": d.isMandatory} for d in datos.requiredDocuments if d.name.strip()
        ])
    if datos.measurementRequirements is not None:
        VacanteRepository.reemplazar_lista(db, RequisitoMedicion, vacancy_id, [{
            "id": m.id, "skill_name": m.skillName.strip(), "category": m.category or "tecnica",
            "description": (m.description or "").strip() or None,
            "min_score_expected": max(0, min(5, m.minScoreExpected)), "is_mandatory": m.isMandatory,
        } for m in datos.measurementRequirements if m.skillName.strip()])
    if datos.exams is not None:
        VacanteRepository.sincronizar_examenes(db, vacancy_id, datos.exams)


class VacanteService:
    @staticmethod
    def listar(db: Session, usuario: UsuarioSesion | None) -> list[dict]:
        staff = es_staff(usuario)
        return armar_vacantes(db, VacanteRepository.get_all(db, solo_activas=not staff), staff)

    @staticmethod
    def obtener(db: Session, vacancy_id: str, usuario: UsuarioSesion | None) -> dict:
        vacante = VacanteRepository.get_by_id(db, vacancy_id)
        if not vacante:
            raise HTTPException(404, "La convocatoria solicitada no existe.")
        staff = es_staff(usuario)
        if not staff and vacante.status != "activa":
            raise HTTPException(403, "Esta convocatoria no está disponible públicamente.")
        return armar_vacantes(db, [vacante], staff)[0]

    @staticmethod
    def crear(db: Session, datos: VacanteEntrada, usuario: UsuarioSesion) -> dict:
        if not ((datos.title or "").strip() and (datos.area or "").strip() and (datos.location or "").strip()):
            raise HTTPException(400, "Título, área y ubicación son obligatorios.")
        vacancy_id = (datos.id or "").strip()
        if not vacancy_id or VacanteRepository.get_by_id(db, vacancy_id):
            vacancy_id = str(uuid.uuid4())
        etapas = limpiar(datos.selectionProcess or [])
        vacante = Vacante(
            id=vacancy_id, title=datos.title.strip(), area=datos.area.strip(), location=datos.location.strip(),
            work_type=datos.workType or "Híbrido", contract_type=datos.contractType or "Tiempo Completo",
            description=(datos.description or "").strip(), about_company=(datos.aboutCompany or "").strip(),
            about_company_image=datos.aboutCompanyImage or None,
            exam_access_mode="admin_enabled_only" if datos.examAccessMode == "admin_enabled_only" else "all_first_stage",
            status=datos.status if datos.status in ESTADOS else "activa",
            company_name=(datos.companyName or "").strip() or COMPANY_NAME,
            company_logo=datos.companyLogo or None, created_by_user_id=usuario.id,
        )
        datos = datos.model_copy(update={campo: getattr(datos, campo) or [] for campo in LISTAS})

        def cambios():
            db.add(vacante)
            db.flush()
            guardar_hijos(db, vacancy_id, datos, etapas if len(etapas) >= 2 else list(ETAPAS_BASE))

        VacanteRepository.en_transaccion(db, cambios)
        return VacanteService.obtener(db, vacancy_id, usuario)

    @staticmethod
    def actualizar(db: Session, vacancy_id: str, datos: VacanteEntrada, usuario: UsuarioSesion) -> dict:
        vacante = VacanteRepository.get_by_id(db, vacancy_id)
        if not vacante:
            raise HTTPException(404, "La convocatoria no existe.")
        etapas = None
        if datos.selectionProcess is not None:
            etapas = limpiar(datos.selectionProcess)
            if len(etapas) < 2:
                raise HTTPException(400, "Las 2 primeras etapas base de la convocatoria no pueden eliminarse.")

        for campo, columna in (("title", "title"), ("area", "area"), ("location", "location"),
                               ("description", "description"), ("aboutCompany", "about_company"),
                               ("companyName", "company_name")):
            valor = getattr(datos, campo)
            if valor is not None:
                setattr(vacante, columna, valor.strip())
        for campo, columna in (("aboutCompanyImage", "about_company_image"), ("companyLogo", "company_logo")):
            if campo in datos.model_fields_set:
                setattr(vacante, columna, getattr(datos, campo) or None)
        vacante.work_type = datos.workType or vacante.work_type
        vacante.contract_type = datos.contractType or vacante.contract_type
        if datos.examAccessMode in MODOS_EXAMEN:
            vacante.exam_access_mode = datos.examAccessMode
        if datos.status in ESTADOS:
            vacante.status = datos.status
        vacante.updated_at = datetime.now(timezone.utc)

        VacanteRepository.en_transaccion(db, lambda: guardar_hijos(db, vacancy_id, datos, etapas))
        return VacanteService.obtener(db, vacancy_id, usuario)

    @staticmethod
    def cambiar_estado(db: Session, vacancy_id: str, estado: str, usuario: UsuarioSesion) -> dict:
        if estado not in ESTADOS:
            raise HTTPException(400, "Estado de convocatoria inválido.")
        return VacanteService.actualizar(db, vacancy_id, VacanteEntrada(status=estado), usuario)

    @staticmethod
    def eliminar(db: Session, vacancy_id: str) -> None:
        vacante = VacanteRepository.get_by_id(db, vacancy_id)
        if not vacante:
            raise HTTPException(404, "La convocatoria no existe.")
        postulaciones = PostulacionRepository.ids_de_vacante(db, vacancy_id)
        VacanteRepository.delete(db, vacante)
        for postulacion_id in postulaciones:  # y sus archivos
            almacenamiento.borrar_carpeta(postulacion_id)


__all__ = ["VacanteService", "ETAPAS_BASE"]
