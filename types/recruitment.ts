export type UserRole = 'candidate' | 'company' | 'admin';

export type UserAccountStatus = 'active' | 'inactive';

export type AuthProvider = 'local' | 'google';

export interface User {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  status?: UserAccountStatus;
  authProvider?: AuthProvider;
  avatarUrl?: string;
  createdAt: string;
}

export interface AdminUserRecord {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  status: UserAccountStatus;
  authProvider: AuthProvider;
  avatarUrl?: string;
  createdAt: string;
  hasCompleteProfile: boolean;
  applicationsCount: number;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterCandidateInput {
  email: string;
  password: string;
  fullName?: string;
}

export interface AuthResponse {
  user: User;
  token?: string;
}

export interface CandidateProfileInput {
  firstName: string;
  lastName: string;
  phone: string;
  gender: 'Masculino' | 'Femenino' | 'Otro' | 'Preferir no decir';
  birthDate: string;
  cityResidence: string;
  disabilityDeclaration: 'Sin discapacidad' | 'Con discapacidad declarada' | 'Prefiero no responder';
  disabilityDetails?: string;
}

export interface MeasurementRequirement {
  id: string;
  vacancyId: string;
  skillName: string;
  category: 'tecnica' | 'herramienta' | 'idioma' | 'blanda';
  description?: string;
  minScoreExpected: number; // 0 to 5
  isMandatory: boolean;
}

export interface RequiredDocument {
  id: string;
  name: string;
  isMandatory: boolean;
}

export type QuestionType = 'single_choice' | 'multiple_choice' | 'open_text';

export interface ExamQuestion {
  id: string;
  text: string;
  type: QuestionType;
  options?: string[];
  correctOptionIndexes?: number[];
  points: number;
}

export type ExamApplicationMode = 'all_first_stage' | 'admin_enabled_only';

export interface VacancyExam {
  id: string;
  title: string;
  description?: string;
  questions: ExamQuestion[];
  isEnabled?: boolean;
}

export interface Vacancy {
  id: string;
  title: string; // Puesto
  area: string; // Área / Organización
  location: string;
  workType: 'Presencial' | 'Híbrido' | 'Remoto';
  contractType: 'Tiempo Completo' | 'Medio Tiempo' | 'Proyecto';
  description: string; // Oferta / Descripción
  requirements: string[]; // Requisitos del candidato
  selectionProcess: string[]; // Proceso de selección paso a paso
  aboutCompany: string; // Sobre Nosotros (predeterminado / editable)
  aboutCompanyImage?: string; // Imagen institucional de Sobre Nosotros
  benefits: string[]; // Beneficios
  requiredDocuments: RequiredDocument[]; // Documentación requerida configurable
  exams: VacancyExam[]; // Pruebas dinámicas asociadas a la convocatoria
  examAccessMode?: ExamApplicationMode; // Modo A: todas en 1ra etapa | Modo B: solo habilitadas por admin
  status: 'activa' | 'borrador' | 'cerrada';
  createdAt: string;
  updatedAt: string;
  companyName: string;
  companyLogo?: string;
  measurementRequirements: MeasurementRequirement[];
}

export interface VacancyTemplate {
  id: string;
  name: string;
  title: string;
  companyName?: string;
  area: string;
  location: string;
  workType: 'Presencial' | 'Híbrido' | 'Remoto';
  contractType: 'Tiempo Completo' | 'Medio Tiempo' | 'Proyecto';
  description: string;
  requirements: string[];
  selectionProcess: string[];
  aboutCompany?: string;
  aboutCompanyImage?: string;
  benefits?: string[];
  measurementRequirements: MeasurementRequirement[];
  requiredDocuments: RequiredDocument[];
  createdAt: string;
}

export type DocumentReviewStatus = 'Pendiente de revisión' | 'Aprobado' | 'Rechazado';

export interface UploadedDocument {
  id?: string;
  documentId: string;
  documentName: string;
  fileName: string;
  fileSize: string;
  fileUrl: string;
  storageProvider?: 'local' | 'google_drive';
  status?: DocumentReviewStatus;
  comentarioRechazo?: string;
  resubmittedAt?: string;
}

export interface CandidateProfile {
  id: string;
  userId: string;
  firstName: string;
  lastName: string;
  email: string;
  phone: string;
  gender: 'Masculino' | 'Femenino' | 'Otro' | 'Preferir no decir';
  birthDate: string; // YYYY-MM-DD
  cityResidence: string;
  disabilityDeclaration: 'Sin discapacidad' | 'Con discapacidad declarada' | 'Prefiero no responder';
  disabilityDetails?: string;
  isComplete: boolean;
  cvFileName?: string;
  cvFileUrl?: string;
  cvFileSize?: string;
  academicRecordFileName?: string;
  academicRecordUrl?: string;
  academicRecordSize?: string;
  uploadedDocuments?: UploadedDocument[];
}

export interface MeasurementAnswer {
  requirementId: string;
  skillName: string;
  score: number; // 0 to 5
}

export interface ExamSubmissionAnswer {
  questionId: string;
  selectedOptionIndexes?: number[];
  textAnswer?: string;
  pointsAwarded: number;
}

export interface ExamSubmission {
  id?: string;
  examId: string;
  examTitle: string;
  answers: ExamSubmissionAnswer[];
  totalScore: number;
  maxScore: number;
  needsManualReview: boolean;
  warningsCount?: number;
  autoSubmittedByWarnings?: boolean;
}

export interface JobApplication {
  id: string;
  vacancyId: string;
  candidateId: string;
  candidateProfile: CandidateProfile;
  submittedAt: string;
  currentStageIndex: number; // 0 = Etapa 1 completada al postular
  answers: MeasurementAnswer[];
  examSubmissions?: ExamSubmission[];
  status: 'Postulado' | 'En Revisión' | 'Preseleccionado' | 'Entrevistado' | 'Contratado' | 'Descartado';
  matchScorePercentage: number;
  notes?: string;
}
