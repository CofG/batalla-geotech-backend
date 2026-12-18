# Datos de entrada y salida de postulaciones y exámenes.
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
    fileUrl: str = ""
    storageProvider: str | None = None
    status: str | None = None
    comentarioRechazo: str | None = None
    resubmittedAt: str | None = None


class PerfilParcial(BaseModel):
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
    fileUrl: str = ""
    storageProvider: str | None = None


class EnvioRespuestaEntrada(BaseModel):
    questionId: str = ""
    selectedOptionIndexes: list[int] | None = None
    textAnswer: str | None = None
    likertValue: int | None = None  # Mini-IPIP
    bestOptionIndex: int | None = None  # Juicio Situacional
    worstOptionIndex: int | None = None


class EnvioExamenEntrada(BaseModel):
    answers: list[EnvioRespuestaEntrada] = []
    warningsCount: int = 0
    autoSubmittedByWarnings: bool = False


class CalificacionEntrada(BaseModel):
    scores: dict = {}  # pregunta -> puntos


class EnvioEnvoltura(BaseModel):
    submission: dict


class PostulacionRespuesta(BaseModel):
    id: str
    vacancyId: str
    candidateId: str
    candidateProfile: dict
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
