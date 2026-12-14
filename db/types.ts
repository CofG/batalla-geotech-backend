/**
 * Tipos de las filas de la base (SQL Server), en camelCase como las usa el código.
 * Las tablas se crean con backend/db/migrations/*.sql.
 */

export interface UserRow {
  id: string;
  uid: string | null;
  email: string;
  passwordHash: string | null;
  fullName: string;
  role: string; // 'candidate' | 'company' | 'admin'
  status: string; // 'active' | 'inactive'
  authProvider: string; // 'local' | 'google'
  avatarUrl: string | null;
  emailVerifiedAt: Date | null;
  tokenVersion: number;
  createdAt: Date;
  updatedAt: Date;
}

export interface CandidateProfileRow {
  id: string;
  userId: string;
  firstName: string;
  lastName: string;
  email: string;
  phone: string;
  gender: string;
  birthDate: string;
  cityResidence: string;
  disabilityDeclaration: string;
  disabilityDetails: string | null;
  isComplete: boolean;
  updatedAt: Date;
}

export interface PasswordResetTokenRow {
  id: string;
  userId: string;
  tokenHash: string;
  expiresAt: Date;
  usedAt: Date | null;
  createdAt: Date;
}

export interface VacancyTemplateRow {
  id: string;
  name: string;
  title: string;
  companyName: string | null;
  area: string;
  location: string;
  workType: string;
  contractType: string;
  description: string;
  requirements: string[];
  selectionProcess: string[];
  aboutCompany: string | null;
  aboutCompanyImage: string | null;
  benefits: string[];
  measurementRequirements: Array<{
    id: string;
    vacancyId: string;
    skillName: string;
    category: 'tecnica' | 'herramienta' | 'idioma' | 'blanda';
    description?: string;
    minScoreExpected: number;
    isMandatory: boolean;
  }>;
  requiredDocuments: Array<{ id: string; name: string; isMandatory: boolean }>;
  createdByUserId: string | null;
  createdAt: Date;
  updatedAt: Date;
}

export interface VacancyRow {
  id: string;
  title: string;
  area: string;
  location: string;
  workType: string;
  contractType: string;
  description: string;
  aboutCompany: string;
  aboutCompanyImage: string | null;
  examAccessMode: string;
  status: string;
  companyName: string;
  companyLogo: string | null;
  createdByUserId: string | null;
  createdAt: Date;
  updatedAt: Date;
}

export interface MeasurementRequirementRow {
  id: string;
  vacancyId: string;
  skillName: string;
  category: string;
  description: string | null;
  minScoreExpected: number;
  isMandatory: boolean;
  sortOrder: number;
}

export interface VacancyExamRow {
  id: string;
  vacancyId: string;
  title: string;
  description: string | null;
  isEnabled: boolean;
  sortOrder: number;
  createdAt: Date;
}

export interface ExamQuestionRow {
  id: string;
  examId: string;
  text: string;
  type: string;
  points: number;
  sortOrder: number;
}

export interface ExamOptionRow {
  id: string;
  questionId: string;
  label: string;
  isCorrect: boolean;
  sortOrder: number;
}

export interface ApplicationRow {
  id: string;
  vacancyId: string;
  candidateId: string;
  candidateProfileSnapshot: Record<string, unknown>;
  currentStageIndex: number;
  status: string;
  matchScorePercentage: number;
  notes: string | null;
  submittedAt: Date;
  updatedAt: Date;
}

export interface ApplicationDocumentRow {
  id: string;
  applicationId: string;
  documentId: string;
  documentName: string;
  fileName: string;
  fileSize: string;
  fileUrl: string;
  storageProvider: string;
  status: string;
  comentarioRechazo: string | null;
  resubmittedAt: Date | null;
  reviewedByUserId: string | null;
  updatedAt: Date;
}

export interface ExamSubmissionRow {
  id: string;
  applicationId: string;
  examId: string;
  examTitle: string;
  totalScore: number;
  maxScore: number;
  needsManualReview: boolean;
  warningsCount: number;
  autoSubmittedByWarnings: boolean;
  submittedAt: Date;
  gradedAt: Date | null;
}

/** Valores para INSERT: los campos con valor por defecto en la base son opcionales. */
export type InsertOf<T, Required extends keyof T> = Pick<T, Required> & Partial<T>;
