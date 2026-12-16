import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.models.plantilla import Plantilla
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.repositories.plantilla_repository import PlantillaRepository
from Reclutamiento.app.schemas.vacante import PlantillaEntrada
from Reclutamiento.app.services.vacante_service import ETAPAS_BASE


def plantilla_a_dict(p: Plantilla) -> dict:
    return {
        "id": p.id, "name": p.name, "title": p.title, "companyName": p.company_name,
        "area": p.area, "location": p.location,
        "workType": p.work_type or "Híbrido", "contractType": p.contract_type or "Tiempo Completo",
        "description": p.description, "requirements": p.requirements or [],
        "selectionProcess": p.selection_process or list(ETAPAS_BASE),
        "aboutCompany": p.about_company, "aboutCompanyImage": p.about_company_image,
        "benefits": p.benefits or [], "measurementRequirements": p.measurement_requirements or [],
        "requiredDocuments": p.required_documents or [], "createdAt": p.created_at.isoformat(),
    }


def a_json(items) -> list[dict]:
    """Listas de objetos Pydantic → listas de dicts para guardarlas como texto JSON."""
    return [i.model_dump(exclude_none=True) for i in items]


class PlantillaService:
    @staticmethod
    def listar(db: Session) -> list[dict]:
        return [plantilla_a_dict(p) for p in PlantillaRepository.get_all(db)]

    @staticmethod
    def crear(db: Session, datos: PlantillaEntrada, usuario: UsuarioSesion) -> dict:
        if not (datos.name or "").strip():
            raise HTTPException(400, "El nombre de la plantilla es obligatorio.")
        plantilla_id = (datos.id or "").strip()
        if not plantilla_id or PlantillaRepository.get_by_id(db, plantilla_id):
            plantilla_id = str(uuid.uuid4())
        etapas = datos.selectionProcess if datos.selectionProcess and len(datos.selectionProcess) >= 2 else list(ETAPAS_BASE)
        plantilla = Plantilla(
            id=plantilla_id, name=datos.name.strip(), title=(datos.title or "").strip(),
            company_name=(datos.companyName or "").strip() or None,
            area=(datos.area or "").strip(), location=(datos.location or "").strip(),
            work_type=datos.workType or "Híbrido", contract_type=datos.contractType or "Tiempo Completo",
            description=datos.description or "", requirements=datos.requirements or [],
            selection_process=etapas, about_company=datos.aboutCompany or None,
            about_company_image=datos.aboutCompanyImage or None, benefits=datos.benefits or [],
            measurement_requirements=a_json(datos.measurementRequirements or []),
            required_documents=a_json(datos.requiredDocuments or []), created_by_user_id=usuario.id,
        )
        return plantilla_a_dict(PlantillaRepository.guardar(db, plantilla))

    @staticmethod
    def actualizar(db: Session, plantilla_id: str, datos: PlantillaEntrada) -> dict:
        plantilla = PlantillaRepository.get_by_id(db, plantilla_id)
        if not plantilla:
            raise HTTPException(404, "La plantilla no existe.")
        for campo, columna in (("name", "name"), ("title", "title"), ("area", "area"), ("location", "location")):
            if getattr(datos, campo) is not None:
                setattr(plantilla, columna, getattr(datos, campo).strip())
        for campo, columna in (("companyName", "company_name"), ("aboutCompany", "about_company"),
                               ("aboutCompanyImage", "about_company_image")):
            if campo in datos.model_fields_set:
                setattr(plantilla, columna, getattr(datos, campo) or None)
        if datos.description is not None:
            plantilla.description = datos.description
        plantilla.work_type = datos.workType or plantilla.work_type
        plantilla.contract_type = datos.contractType or plantilla.contract_type
        for campo, columna in (("requirements", "requirements"), ("selectionProcess", "selection_process"),
                               ("benefits", "benefits")):
            if getattr(datos, campo) is not None:
                setattr(plantilla, columna, getattr(datos, campo))
        if datos.measurementRequirements is not None:
            plantilla.measurement_requirements = a_json(datos.measurementRequirements)
        if datos.requiredDocuments is not None:
            plantilla.required_documents = a_json(datos.requiredDocuments)
        plantilla.updated_at = datetime.now(timezone.utc)
        return plantilla_a_dict(PlantillaRepository.guardar(db, plantilla))

    @staticmethod
    def eliminar(db: Session, plantilla_id: str) -> None:
        plantilla = PlantillaRepository.get_by_id(db, plantilla_id)
        if not plantilla:
            raise HTTPException(404, "La plantilla no existe.")
        PlantillaRepository.delete(db, plantilla)


__all__ = ["PlantillaService"]
