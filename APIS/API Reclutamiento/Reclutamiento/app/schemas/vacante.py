"""Convocatorias, exámenes y plantillas. Campos en camelCase: es el formato del frontend.

En las entradas todo es opcional: en un PUT, lo que no se envía se conserva
(model_fields_set dice qué campos llegaron realmente).
"""
from pydantic import BaseModel


# ---------- Piezas compartidas ----------
class DocumentoRequerido(BaseModel):
    id: str | None = None
    name: str = ""
    isMandatory: bool = True


class RequisitoMedicionEsquema(BaseModel):
    id: str | None = None
    vacancyId: str | None = None
    skillName: str = ""
    category: str = "tecnica"
    description: str | None = None
    minScoreExpected: int = 3
    isMandatory: bool = True


class PreguntaEsquema(BaseModel):
    id: str | None = None
    text: str = ""
    type: str = "open_text"
    options: list[str] | None = None
    correctOptionIndexes: list[int] | None = None  # solo el staff las ve
    points: int = 10


class ExamenEsquema(BaseModel):
    id: str | None = None
    title: str = ""
    description: str | None = None
    questions: list[PreguntaEsquema] = []
    isEnabled: bool | None = None


# ---------- Convocatorias ----------
class VacanteEntrada(BaseModel):
    id: str | None = None
    title: str | None = None
    area: str | None = None
    location: str | None = None
    workType: str | None = None
    contractType: str | None = None
    description: str | None = None
    requirements: list[str] | None = None
    selectionProcess: list[str] | None = None
    aboutCompany: str | None = None
    aboutCompanyImage: str | None = None
    benefits: list[str] | None = None
    requiredDocuments: list[DocumentoRequerido] | None = None
    exams: list[ExamenEsquema] | None = None
    examAccessMode: str | None = None
    status: str | None = None
    companyName: str | None = None
    companyLogo: str | None = None
    measurementRequirements: list[RequisitoMedicionEsquema] | None = None


class EstadoEntrada(BaseModel):
    status: str = ""


class VacanteRespuesta(BaseModel):
    id: str
    title: str
    area: str
    location: str
    workType: str
    contractType: str
    description: str
    requirements: list[str]
    selectionProcess: list[str]
    aboutCompany: str
    aboutCompanyImage: str | None = None
    benefits: list[str]
    requiredDocuments: list[DocumentoRequerido]
    exams: list[ExamenEsquema]
    examAccessMode: str
    status: str
    createdAt: str
    updatedAt: str
    companyName: str
    companyLogo: str | None = None
    measurementRequirements: list[RequisitoMedicionEsquema]


class VacantesEnvoltura(BaseModel):
    vacancies: list[VacanteRespuesta]


class VacanteEnvoltura(BaseModel):
    vacancy: VacanteRespuesta


# ---------- Plantillas ----------
class PlantillaEntrada(BaseModel):
    id: str | None = None
    name: str | None = None
    title: str | None = None
    companyName: str | None = None
    area: str | None = None
    location: str | None = None
    workType: str | None = None
    contractType: str | None = None
    description: str | None = None
    requirements: list[str] | None = None
    selectionProcess: list[str] | None = None
    aboutCompany: str | None = None
    aboutCompanyImage: str | None = None
    benefits: list[str] | None = None
    measurementRequirements: list[RequisitoMedicionEsquema] | None = None
    requiredDocuments: list[DocumentoRequerido] | None = None


class PlantillaRespuesta(BaseModel):
    id: str
    name: str
    title: str
    companyName: str | None = None
    area: str
    location: str
    workType: str
    contractType: str
    description: str
    requirements: list[str]
    selectionProcess: list[str]
    aboutCompany: str | None = None
    aboutCompanyImage: str | None = None
    benefits: list[str]
    measurementRequirements: list[RequisitoMedicionEsquema]
    requiredDocuments: list[DocumentoRequerido]
    createdAt: str


class PlantillasEnvoltura(BaseModel):
    templates: list[PlantillaRespuesta]


class PlantillaEnvoltura(BaseModel):
    template: PlantillaRespuesta


class ExamenesEntrada(BaseModel):
    exams: list[ExamenEsquema] = []
    examAccessMode: str | None = None  # all_first_stage | admin_enabled_only


class ExamenesEnvoltura(BaseModel):
    exams: list[ExamenEsquema]


class OkRespuesta(BaseModel):
    ok: bool = True
