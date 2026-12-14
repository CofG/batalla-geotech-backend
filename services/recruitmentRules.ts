import { AppError } from '../errors.ts';
import type { JobApplication } from '../types/recruitment.ts';
import type { AuthenticatedUser } from '../middlewares/auth.ts';
import type { ExamOptionRow, ExamQuestionRow } from '../repositories/recruitmentRepository.ts';

export const VALID_APPLICATION_STATUSES: JobApplication['status'][] = [
  'Postulado',
  'En Revisión',
  'Preseleccionado',
  'Entrevistado',
  'Contratado',
  'Descartado',
];

export const DEFAULT_BASE_STAGES: [string, string] = [
  'Postulación en plataforma',
  'Revisión de CV y Récord de Notas',
];

export const ALLOWED_INLINE_DOCUMENT_MIMES = new Set([
  'application/pdf',
  'image/png',
  'image/jpeg',
  'image/jpg',
  'image/gif',
  'image/webp',
]);

export function isStaffRole(user?: AuthenticatedUser | null): boolean {
  return user?.role === 'company' || user?.role === 'admin';
}

/**
 * Protects the 2 base stages of a vacancy when updating selectionProcess.
 */
export function resolveProtectedSelectionStages(
  rawStages: string[] | undefined,
  enforceBaseCount: boolean
): string[] | undefined {
  if (!Array.isArray(rawStages)) return undefined;
  const cleanedStages = rawStages.map((s) => s.trim()).filter(Boolean);
  if (enforceBaseCount && cleanedStages.length < 2) {
    throw new AppError(
      400,
      'Las 2 primeras etapas base de la convocatoria no pueden eliminarse.'
    );
  }
  return cleanedStages.length >= 2 ? cleanedStages : [...DEFAULT_BASE_STAGES];
}

export function getStageIndexForStatus(
  status: JobApplication['status'],
  totalStages: number,
  fallbackIndex = 0
): number {
  const maxIdx = Math.max(0, totalStages - 1);
  switch (status) {
    case 'Postulado':
      return 0;
    case 'En Revisión':
      return Math.min(1, maxIdx);
    case 'Preseleccionado':
      return Math.min(2, maxIdx);
    case 'Entrevistado':
      return Math.min(3, maxIdx);
    case 'Contratado':
      return maxIdx;
    case 'Descartado':
    default:
      return fallbackIndex;
  }
}

export function getStatusForStageIndex(
  stageIndex: number,
  totalStages: number
): JobApplication['status'] {
  const maxIdx = Math.max(0, totalStages - 1);
  if (stageIndex <= 0) return 'Postulado';
  if (totalStages >= 2 && stageIndex >= maxIdx) return 'Contratado';
  if (stageIndex === 1) return 'En Revisión';
  if (stageIndex === 2) return 'Preseleccionado';
  return 'Entrevistado';
}

export function calculateMatchScore(
  requirements: Array<{ id: string; minScoreExpected: number; isMandatory: boolean }>,
  answers: Array<{ requirementId: string; score: number }>
): number {
  if (!requirements.length) return 100;
  let totalWeight = 0;
  let earned = 0;

  for (const req of requirements) {
    const weight = req.isMandatory ? 2 : 1;
    totalWeight += weight;
    const ans = answers.find((a) => a.requirementId === req.id);
    const score = Math.max(0, Math.min(5, Number(ans?.score ?? 0)));
    const expected = Math.max(1, Math.min(5, Number(req.minScoreExpected || 1)));
    const ratio = Math.min(1, score / expected);
    earned += ratio * weight;
  }

  return Math.round((earned / Math.max(1, totalWeight)) * 100);
}

export function gradeExamSubmissionAnswers(params: {
  questions: ExamQuestionRow[];
  optionsByQ: Map<string, ExamOptionRow[]>;
  inputAnswers: Array<{
    questionId: string;
    selectedOptionIndexes?: number[];
    textAnswer?: string;
  }>;
  warningsCountInput?: number;
  autoSubmittedInput?: boolean;
}) {
  const warningsCount = Math.max(0, Math.min(10, Number(params.warningsCountInput ?? 0)));
  const autoSubmittedByWarnings = Boolean(params.autoSubmittedInput) || warningsCount >= 3;

  let totalScore = 0;
  let maxScore = 0;
  let needsManualReview = false;

  const gradedAnswers: Array<{
    questionId: string;
    selectedOptionIndexes: number[];
    textAnswer: string | null;
    pointsAwarded: number;
    optionIds: Array<{ optionId: string | null; optionIndex: number }>;
  }> = [];

  for (const q of params.questions) {
    maxScore += q.points;
    const ans = params.inputAnswers.find((a) => a.questionId === q.id);
    const qOpts = params.optionsByQ.get(q.id) || [];

    if (q.type === 'open_text') {
      needsManualReview = true;
      gradedAnswers.push({
        questionId: q.id,
        selectedOptionIndexes: [],
        textAnswer: (ans?.textAnswer?.trim() || '').slice(0, 10000),
        pointsAwarded: 0,
        optionIds: [],
      });
      continue;
    }

    const selected = Array.from(
      new Set(
        (Array.isArray(ans?.selectedOptionIndexes) ? ans.selectedOptionIndexes : []).filter(
          (idx) => Number.isInteger(idx) && idx >= 0 && idx < qOpts.length
        )
      )
    ).sort((a, b) => a - b);

    const correctIndexes = qOpts
      .map((o, idx) => (o.isCorrect ? idx : -1))
      .filter((idx) => idx >= 0);

    let pointsAwarded = 0;
    if (q.type === 'single_choice') {
      if (selected.length === 1 && correctIndexes.includes(selected[0])) {
        pointsAwarded = q.points;
      }
    } else if (q.type === 'multiple_choice' && correctIndexes.length > 0) {
      const correctSet = new Set(correctIndexes);
      const correctSelected = selected.filter((idx) => correctSet.has(idx)).length;
      const wrongSelected = selected.filter((idx) => !correctSet.has(idx)).length;
      const rawRatio = Math.max(0, (correctSelected - wrongSelected) / correctIndexes.length);
      pointsAwarded = Math.round(rawRatio * q.points);
    }

    totalScore += pointsAwarded;
    gradedAnswers.push({
      questionId: q.id,
      selectedOptionIndexes: selected,
      textAnswer: null,
      pointsAwarded,
      optionIds: selected.map((idx) => ({
        optionId: qOpts[idx]?.id || null,
        optionIndex: idx,
      })),
    });
  }

  return {
    totalScore,
    maxScore,
    needsManualReview,
    warningsCount,
    autoSubmittedByWarnings,
    gradedAnswers,
  };
}

/**
 * Generates an RFC 5987 safe Content-Disposition header for Unicode filenames.
 */
export function buildSafeContentDisposition(fileName: string, inline: boolean): string {
  const rawFileName = (fileName || 'documento').replace(/[\r\n]/g, '').slice(0, 180);
  const asciiFileName =
    rawFileName
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^\x20-\x7E]/g, '_')
      .replace(/["\\;]/g, '_')
      .trim() || 'documento';
  const utf8FileName = encodeURIComponent(rawFileName).replace(
    /['()*]/g,
    (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`
  );
  return `${inline ? 'inline' : 'attachment'}; filename="${asciiFileName}"; filename*=UTF-8''${utf8FileName}`;
}
