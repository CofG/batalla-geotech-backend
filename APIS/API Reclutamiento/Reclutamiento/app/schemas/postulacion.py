"""Postulaciones. Campos en camelCase (formato del frontend)."""
from pydantic import BaseModel, ConfigDict


class RespuestaMedicionEsquema(BaseModel):
    requirementId: str = ""
    skillName: str = ""
    score: float = 0


class DocumentoSubido(BaseModel):
    id: str | None = None
    documentId: str = ""
    documentName: str = ""
    fileName: str = ""
    fileSize: str = ""
    fileUrl: str = ""  # en la entrada: data URL (base64) | en la salida: ruta /api/.../file
    storageProvider: str | None = None
    status: str | None = None
    comentarioRechazo: str | None = None
    resubmittedAt: str | None = None


class PerfilParcial(BaseModel):
    """Datos del perfil que el asistente de postulación puede corregir al enviar."""

    model_config = ConfigDict(extra="ignore")
    firstName: str | None = None
    lastName: str | None = None
    phone: str | None = None
    gender: str | None = None
    birthDate: str | None = None
    cityResidence: str | None = None
    disabilityDeclaration: str | None = None
    disabilityDetails: str | None = None
    cvFileName: str | None = None
    cvFileSize: str | None = None
    cvFileUrl: str | None = None
    academicRecordFileName: str | None = None
    academicRecordSize: str | None = None
    academicRecordUrl: str | None = None
    uploadedDocuments: list[DocumentoSubido] | None = None


class PostulacionEntrada(BaseModel):
    vacancyId: str = ""
    answers: list[RespuestaMedicionEsquema] = []
    uploadedDocuments: list[DocumentoSubido] | None = None
    candidateProfile: PerfilParcial | None = None


class EtapaEntrada(BaseModel):
    status: str | None = None
    currentStageIndex: int | None = None
    notes: str | None = None


class RevisionEntrada(BaseModel):
    status: str = ""  # Pendiente de revisión | Aprobado | Rechazado
    comentarioRechazo: str | None = None


class SubsanarEntrada(BaseModel):
    fileName: str = ""
    fileSize: str = ""
    fileUrl: str = ""  # data URL (base64)
    storageProvider: str | None = None


class EnvioRespuestaEntrada(BaseModel):
    questionId: str = ""
    selectedOptionIndexes: list[int] | None = None
    textAnswer: str | None = None


class EnvioExamenEntrada(BaseModel):
    answers: list[EnvioRespuestaEntrada] = []
    warningsCount: int = 0
    autoSubmittedByWarnings: bool = False


class CalificacionEntrada(BaseModel):
    scores: dict = {}  # questionId → puntos asignados a mano (lo que no sea número se ignora)


class EnvioEnvoltura(BaseModel):
    submission: dict


class PostulacionRespuesta(BaseModel):
    id: str
    vacancyId: str
    candidateId: str
    candidateProfile: dict  # copia del perfil + uploadedDocuments
    submittedAt: str
    currentStageIndex: int
    answers: list[dict]
    examSubmissions: list[dict]
    status: str
    matchScorePercentage: int
    notes: str | None = None


class PostulacionesEnvoltura(BaseModel):
    applications: list[PostulacionRespuesta]


class PostulacionEnvoltura(BaseModel):
    application: PostulacionRespuesta
