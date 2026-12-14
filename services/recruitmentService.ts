import crypto from 'node:crypto';
import { AppError, handleDbError } from '../errors.ts';
import { validateAdultBirthDate } from '../validators/ageValidation.ts';
import type {
  CandidateProfile,
  DocumentReviewStatus,
  ExamSubmission,
  JobApplication,
  UploadedDocument,
  Vacancy,
  VacancyExam,
  VacancyTemplate,
} from '../types/recruitment.ts';
import type { AuthenticatedUser } from '../middlewares/auth.ts';
import { authRepository } from '../repositories/authRepository.ts';
import {
  mapTemplateRow,
  recruitmentRepository,
} from '../repositories/recruitmentRepository.ts';
import { isProfileComplete } from './authService.ts';
import {
  ALLOWED_INLINE_DOCUMENT_MIMES,
  DEFAULT_BASE_STAGES,
  VALID_APPLICATION_STATUSES,
  calculateMatchScore,
  getStageIndexForStatus,
  getStatusForStageIndex,
  gradeExamSubmissionAnswers,
  isStaffRole,
  resolveProtectedSelectionStages,
} from './recruitmentRules.ts';
import { validateDocumentFile } from '../utils/fileValidation.ts';
import { recordAudit } from '../repositories/auditRepository.ts';
import {
  sendApplicationReceivedEmail,
  sendApplicationStatusEmail,
  sendDocumentRejectedEmail,
} from './emailService.ts';

const VALID_VACANCY_STATUSES: Vacancy['status'][] = ['activa', 'borrador', 'cerrada'];
const MAX_DOCUMENTS_PER_APPLICATION = 20;

/** Límites de largo para los textos de una convocatoria/plantilla (evita abusos). */
function assertVacancyTextLimits(payload: Partial<Vacancy> & { name?: string }) {
  const limits: Array<[unknown, number, string]> = [
    [payload.title, 200, 'El título'],
    [payload.name, 200, 'El nombre de la plantilla'],
    [payload.area, 200, 'El área'],
    [payload.location, 200, 'La ubicación'],
    [payload.companyName, 200, 'El nombre de la empresa'],
    [payload.description, 20000, 'La descripción'],
    [payload.aboutCompany, 10000, 'El texto "Sobre la empresa"'],
  ];
  for (const [value, max, label] of limits) {
    if (typeof value === 'string' && value.length > max) {
      throw new AppError(400, `${label} supera el máximo de ${max} caracteres.`);
    }
  }
  const lists: Array<[unknown, number, string]> = [
    [payload.requirements, 100, 'requisitos'],
    [payload.benefits, 100, 'beneficios'],
    [payload.selectionProcess, 30, 'etapas'],
    [payload.requiredDocuments, 30, 'documentos requeridos'],
    [payload.measurementRequirements, 100, 'habilidades a medir'],
    [payload.exams, 30, 'exámenes'],
  ];
  for (const [value, max, label] of lists) {
    if (Array.isArray(value) && value.length > max) {
      throw new AppError(400, `Se permiten como máximo ${max} ${label}.`);
    }
  }
  if (payload.status !== undefined && !VALID_VACANCY_STATUSES.includes(payload.status)) {
    throw new AppError(400, 'Estado de convocatoria inválido.');
  }
}

/** Visitantes sin cuenta: se muestran los exámenes (título, cantidad) pero no las preguntas. */
function hideExamQuestionsForAnonymous(vacancy: Vacancy, user?: AuthenticatedUser | null): Vacancy {
  if (user) return vacancy;
  return {
    ...vacancy,
    exams: (vacancy.exams || []).map((ex) => ({ ...ex, questions: [] })),
  };
}

/** Datos de contacto del postulante para notificaciones por correo. */
async function getCandidateContact(candidateId: string) {
  const userRow = await authRepository.findUserById(candidateId);
  if (!userRow) return null;
  return { email: userRow.email, name: userRow.fullName };
}

// ---------- Vacancies ----------

export async function listVacancies(user?: AuthenticatedUser | null): Promise<Vacancy[]> {
  try {
    const staff = isStaffRole(user);
    const rows = await recruitmentRepository.findVacancyRows(!staff);
    const hydrated = await recruitmentRepository.hydrateVacancies(rows, staff);
    return hydrated.map((v) => hideExamQuestionsForAnonymous(v, user));
  } catch (err) {
    handleDbError('listVacancies', err, 'No se pudieron cargar las convocatorias.');
  }
}

export async function getVacancyById(
  id: string,
  user?: AuthenticatedUser | null
): Promise<Vacancy> {
  try {
    const row = await recruitmentRepository.findVacancyRowById(id);
    if (!row) {
      throw new AppError(404, 'La convocatoria solicitada no existe.');
    }
    const staff = isStaffRole(user);
    if (!staff && row.status !== 'activa') {
      throw new AppError(403, 'Esta convocatoria no está disponible públicamente.');
    }
    const [hydrated] = await recruitmentRepository.hydrateVacancies([row], staff);
    return hideExamQuestionsForAnonymous(hydrated, user);
  } catch (err) {
    handleDbError('getVacancyById', err, 'No se pudo obtener el detalle de la convocatoria.');
  }
}

export async function createVacancy(
  payload: Omit<Vacancy, 'id' | 'createdAt' | 'updatedAt'> & { id?: string },
  user: AuthenticatedUser
): Promise<Vacancy> {
  if (!payload.title?.trim() || !payload.area?.trim() || !payload.location?.trim()) {
    throw new AppError(400, 'Título, área y ubicación son obligatorios.');
  }
  assertVacancyTextLimits(payload);

  try {
    const vacancyId = payload.id?.trim() || crypto.randomUUID();
    const companyName =
      payload.companyName?.trim() || process.env['VITE_COMPANY_NAME']?.trim() || 'BATALLA GEOTECH';

    const stagesToSave =
      payload.selectionProcess && payload.selectionProcess.length >= 2
        ? payload.selectionProcess.map((s) => s.trim()).filter(Boolean)
        : [...DEFAULT_BASE_STAGES];

    await recruitmentRepository.insertVacancyWithChildren(
      {
        id: vacancyId,
        title: payload.title.trim(),
        area: payload.area.trim(),
        location: payload.location.trim(),
        workType: payload.workType || 'Híbrido',
        contractType: payload.contractType || 'Tiempo Completo',
        description: payload.description?.trim() || '',
        aboutCompany: payload.aboutCompany?.trim() || '',
        aboutCompanyImage: payload.aboutCompanyImage || null,
        examAccessMode:
          payload.examAccessMode === 'admin_enabled_only'
            ? 'admin_enabled_only'
            : 'all_first_stage',
        status: payload.status || 'activa',
        companyName,
        companyLogo: payload.companyLogo || null,
        createdByUserId: user.id,
      },
      {
        requirements: payload.requirements || [],
        benefits: payload.benefits || [],
        requiredDocuments: payload.requiredDocuments || [],
        measurementRequirements: payload.measurementRequirements || [],
        exams: payload.exams || [],
      },
      stagesToSave.length >= 2 ? stagesToSave : [...DEFAULT_BASE_STAGES]
    );

    return await getVacancyById(vacancyId, user);
  } catch (err) {
    handleDbError('createVacancy', err, 'No se pudo crear la convocatoria.');
  }
}

export async function updateVacancy(
  id: string,
  payload: Partial<Vacancy>,
  user: AuthenticatedUser
): Promise<Vacancy> {
  assertVacancyTextLimits(payload);
  try {
    const updated = await recruitmentRepository.updateVacancyWithChildren({
      id,
      buildUpdates: (existing) => ({
        title: payload.title !== undefined ? payload.title.trim() : existing.title,
        area: payload.area !== undefined ? payload.area.trim() : existing.area,
        location: payload.location !== undefined ? payload.location.trim() : existing.location,
        workType: payload.workType || existing.workType,
        contractType: payload.contractType || existing.contractType,
        description:
          payload.description !== undefined ? payload.description.trim() : existing.description,
        aboutCompany:
          payload.aboutCompany !== undefined
            ? payload.aboutCompany.trim()
            : existing.aboutCompany,
        aboutCompanyImage:
          payload.aboutCompanyImage !== undefined
            ? payload.aboutCompanyImage || null
            : existing.aboutCompanyImage,
        examAccessMode:
          payload.examAccessMode === 'admin_enabled_only' ||
          payload.examAccessMode === 'all_first_stage'
            ? payload.examAccessMode
            : existing.examAccessMode,
        status: payload.status || existing.status,
        companyName:
          payload.companyName !== undefined ? payload.companyName.trim() : existing.companyName,
        companyLogo:
          payload.companyLogo !== undefined
            ? payload.companyLogo || null
            : existing.companyLogo,
        updatedAt: new Date(),
      }),
      children: payload,
      resolveStages: (stages) => resolveProtectedSelectionStages(stages, true),
    });

    if (!updated) {
      throw new AppError(404, 'La convocatoria no existe.');
    }

    return await getVacancyById(id, user);
  } catch (err) {
    handleDbError('updateVacancy', err, 'No se pudo actualizar la convocatoria.');
  }
}

export async function updateVacancyStatus(
  id: string,
  status: Vacancy['status'],
  user: AuthenticatedUser
): Promise<Vacancy> {
  if (!['activa', 'borrador', 'cerrada'].includes(status)) {
    throw new AppError(400, 'Estado de convocatoria inválido.');
  }
  return updateVacancy(id, { status }, user);
}

export async function deleteVacancy(id: string, actor?: AuthenticatedUser): Promise<void> {
  try {
    const existing = await recruitmentRepository.findVacancyRowById(id);
    const deleted = await recruitmentRepository.deleteVacancyById(id);
    if (!deleted) {
      throw new AppError(404, 'La convocatoria no existe.');
    }
    void recordAudit({
      actor,
      action: 'vacancy.deleted',
      entityType: 'vacancy',
      entityId: id,
      details: { title: existing?.title },
    });
  } catch (err) {
    handleDbError('deleteVacancy', err, 'No se pudo eliminar la convocatoria.');
  }
}

// ---------- Templates ----------

export async function listTemplates(): Promise<VacancyTemplate[]> {
  try {
    const rows = await recruitmentRepository.findAllTemplateRows();
    return rows.map(mapTemplateRow);
  } catch (err) {
    handleDbError('listTemplates', err, 'No se pudieron cargar las plantillas.');
  }
}

export async function createTemplate(
  payload: Omit<VacancyTemplate, 'id' | 'createdAt'> & { id?: string },
  user: AuthenticatedUser
): Promise<VacancyTemplate> {
  if (!payload.name?.trim()) {
    throw new AppError(400, 'El nombre de la plantilla es obligatorio.');
  }
  assertVacancyTextLimits(payload as Partial<Vacancy> & { name?: string });
  try {
    const row = await recruitmentRepository.insertTemplate({
      id: payload.id?.trim() || crypto.randomUUID(),
      name: payload.name.trim(),
      title: payload.title?.trim() || '',
      companyName: payload.companyName?.trim() || null,
      area: payload.area?.trim() || '',
      location: payload.location?.trim() || '',
      workType: payload.workType || 'Híbrido',
      contractType: payload.contractType || 'Tiempo Completo',
      description: payload.description || '',
      requirements: payload.requirements || [],
      selectionProcess:
        payload.selectionProcess && payload.selectionProcess.length >= 2
          ? payload.selectionProcess
          : [...DEFAULT_BASE_STAGES],
      aboutCompany: payload.aboutCompany || null,
      aboutCompanyImage: payload.aboutCompanyImage || null,
      benefits: payload.benefits || [],
      measurementRequirements: payload.measurementRequirements || [],
      requiredDocuments: payload.requiredDocuments || [],
      createdByUserId: user.id,
    });
    return mapTemplateRow(row);
  } catch (err) {
    handleDbError('createTemplate', err, 'No se pudo guardar la plantilla.');
  }
}

export async function updateTemplate(
  id: string,
  payload: Partial<VacancyTemplate>
): Promise<VacancyTemplate> {
  assertVacancyTextLimits(payload as Partial<Vacancy> & { name?: string });
  try {
    const existing = await recruitmentRepository.findTemplateRowById(id);
    if (!existing) {
      throw new AppError(404, 'La plantilla no existe.');
    }

    const updated = await recruitmentRepository.updateTemplateById(id, {
      name: payload.name !== undefined ? payload.name.trim() : existing.name,
      title: payload.title !== undefined ? payload.title.trim() : existing.title,
      companyName:
        payload.companyName !== undefined ? payload.companyName || null : existing.companyName,
      area: payload.area !== undefined ? payload.area.trim() : existing.area,
      location: payload.location !== undefined ? payload.location.trim() : existing.location,
      workType: payload.workType || existing.workType,
      contractType: payload.contractType || existing.contractType,
      description: payload.description !== undefined ? payload.description : existing.description,
      requirements: payload.requirements ?? existing.requirements,
      selectionProcess: payload.selectionProcess ?? existing.selectionProcess,
      aboutCompany:
        payload.aboutCompany !== undefined ? payload.aboutCompany || null : existing.aboutCompany,
      aboutCompanyImage:
        payload.aboutCompanyImage !== undefined
          ? payload.aboutCompanyImage || null
          : existing.aboutCompanyImage,
      benefits: payload.benefits ?? existing.benefits,
      measurementRequirements:
        payload.measurementRequirements ?? existing.measurementRequirements,
      requiredDocuments: payload.requiredDocuments ?? existing.requiredDocuments,
      updatedAt: new Date(),
    });
    return mapTemplateRow(updated);
  } catch (err) {
    handleDbError('updateTemplate', err, 'No se pudo actualizar la plantilla.');
  }
}

export async function deleteTemplate(id: string): Promise<void> {
  try {
    const deleted = await recruitmentRepository.deleteTemplateById(id);
    if (!deleted) {
      throw new AppError(404, 'La plantilla no existe.');
    }
  } catch (err) {
    handleDbError('deleteTemplate', err, 'No se pudo eliminar la plantilla.');
  }
}

// ---------- Applications ----------

export async function listApplications(
  user: AuthenticatedUser,
  vacancyId?: string,
  pagination?: { limit?: number; offset?: number }
): Promise<JobApplication[]> {
  try {
    const staff = isStaffRole(user);
    const rows = await recruitmentRepository.findApplicationRows({
      staff,
      userId: user.id,
      vacancyId,
      limit: pagination?.limit,
      offset: pagination?.offset,
    });
    const apps = await recruitmentRepository.hydrateApplications(rows);
    // Las notas internas de RR. HH. nunca se envían al postulante.
    return staff ? apps : apps.map((a) => ({ ...a, notes: undefined }));
  } catch (err) {
    handleDbError('listApplications', err, 'No se pudieron cargar las postulaciones.');
  }
}

export async function createApplication(
  user: AuthenticatedUser,
  payload: {
    vacancyId: string;
    answers: Array<{ requirementId: string; skillName: string; score: number }>;
    uploadedDocuments?: UploadedDocument[];
    candidateProfile?: Partial<CandidateProfile>;
  }
): Promise<JobApplication> {
  if (!payload.vacancyId) {
    throw new AppError(400, 'Debes seleccionar una convocatoria.');
  }

  try {
    const vac = await recruitmentRepository.findVacancyRowById(payload.vacancyId);
    if (!vac) {
      throw new AppError(404, 'La convocatoria no existe.');
    }
    if (vac.status !== 'activa') {
      throw new AppError(400, 'Esta convocatoria ya no acepta nuevas postulaciones.');
    }

    const existing = await recruitmentRepository.findApplicationByVacancyAndCandidate(
      payload.vacancyId,
      user.id
    );
    if (existing) {
      throw new AppError(409, 'Ya enviaste una postulación para esta convocatoria.');
    }

    const profileRow = await authRepository.findProfileByUserId(user.id);
    const baseProfile: CandidateProfile | null = profileRow
      ? {
          id: profileRow.id,
          userId: profileRow.userId,
          firstName: profileRow.firstName,
          lastName: profileRow.lastName,
          email: profileRow.email,
          phone: profileRow.phone,
          gender: (profileRow.gender as CandidateProfile['gender']) || 'Preferir no decir',
          birthDate: profileRow.birthDate,
          cityResidence: profileRow.cityResidence,
          disabilityDeclaration:
            (profileRow.disabilityDeclaration as CandidateProfile['disabilityDeclaration']) ||
            'Sin discapacidad',
          disabilityDetails: profileRow.disabilityDetails || undefined,
          isComplete: profileRow.isComplete,
        }
      : null;

    if (!isProfileComplete(baseProfile)) {
      throw new AppError(
        400,
        'Debes completar tu perfil de postulante antes de enviar una postulación.'
      );
    }

    const birthDateToValidate = (
      payload.candidateProfile?.birthDate ||
      baseProfile!.birthDate ||
      ''
    ).trim();
    const ageError = validateAdultBirthDate(birthDateToValidate);
    if (ageError) {
      throw new AppError(400, ageError);
    }

    // Autoevaluación: solo se aceptan habilidades que realmente pertenecen a la convocatoria
    // (una por habilidad) y el nombre se toma de la BD, no de lo que envía el navegador.
    const measReqs = await recruitmentRepository.findMeasurementRequirements(payload.vacancyId);
    const measById = new Map(measReqs.map((m) => [m.id, m]));
    const seenReq = new Set<string>();
    const reqAnswers = (Array.isArray(payload.answers) ? payload.answers : [])
      .filter((a) => a && typeof a.requirementId === 'string' && measById.has(a.requirementId))
      .filter((a) => (seenReq.has(a.requirementId) ? false : (seenReq.add(a.requirementId), true)))
      .map((a) => ({
        requirementId: a.requirementId,
        skillName: measById.get(a.requirementId)!.skillName,
        score: Math.max(0, Math.min(5, Math.round(Number(a.score) || 0))),
      }));
    const matchScorePercentage = calculateMatchScore(measReqs, reqAnswers);

    const rawDocs = Array.isArray(payload.uploadedDocuments)
      ? payload.uploadedDocuments
      : payload.candidateProfile?.uploadedDocuments || [];
    if (rawDocs.length > MAX_DOCUMENTS_PER_APPLICATION) {
      throw new AppError(400, 'Se adjuntaron demasiados documentos.');
    }

    // Documentos: se valida tipo y tamaño REAL de cada archivo en el servidor.
    const requiredDocs = await recruitmentRepository.findRequiredDocuments(payload.vacancyId);
    const requiredById = new Map(requiredDocs.map((d) => [d.id, d]));
    const seenDocs = new Set<string>();
    const docsInput: UploadedDocument[] = [];
    for (const d of rawDocs) {
      const documentId = String(d?.documentId || '').trim().slice(0, 200);
      if (!documentId || seenDocs.has(documentId)) continue;
      seenDocs.add(documentId);
      const validated = validateDocumentFile({ fileName: d.fileName, fileUrl: d.fileUrl });
      docsInput.push({
        ...d,
        documentId,
        documentName: (requiredById.get(documentId)?.name || d.documentName || documentId).slice(0, 200),
        fileName: validated.fileName,
        fileUrl: validated.fileUrl,
        fileSize: String(d.fileSize || 'PDF').slice(0, 30),
        storageProvider: 'local',
      });
    }

    // Documentos obligatorios de la convocatoria (si la convocatoria los define).
    const missingMandatory = requiredDocs.filter((rd) => rd.isMandatory && !seenDocs.has(rd.id));
    if (missingMandatory.length) {
      throw new AppError(
        400,
        `Falta adjuntar documentos obligatorios: ${missingMandatory.map((m) => m.name).join(', ')}.`
      );
    }

    const appId = crypto.randomUUID();
    // En la "foto" del perfil no se guardan enlaces de archivos (solo nombres).
    const sanitizeSnapshotUrl = (_url?: string) => undefined;

    const mergedProfile: CandidateProfile = {
      ...baseProfile!,
      firstName: payload.candidateProfile?.firstName?.trim() || baseProfile!.firstName,
      lastName: payload.candidateProfile?.lastName?.trim() || baseProfile!.lastName,
      phone: payload.candidateProfile?.phone?.trim() || baseProfile!.phone,
      gender:
        (payload.candidateProfile?.gender as CandidateProfile['gender']) ||
        baseProfile!.gender,
      birthDate: payload.candidateProfile?.birthDate?.trim() || baseProfile!.birthDate,
      cityResidence:
        payload.candidateProfile?.cityResidence?.trim() || baseProfile!.cityResidence,
      disabilityDeclaration:
        (payload.candidateProfile?.disabilityDeclaration as CandidateProfile['disabilityDeclaration']) ||
        baseProfile!.disabilityDeclaration,
      disabilityDetails:
        payload.candidateProfile?.disabilityDeclaration === 'Con discapacidad declarada'
          ? payload.candidateProfile?.disabilityDetails?.trim() || baseProfile!.disabilityDetails
          : payload.candidateProfile?.disabilityDeclaration
            ? undefined
            : baseProfile!.disabilityDetails,
      isComplete: true,
    };

    const snapshot: CandidateProfile = {
      ...mergedProfile,
      cvFileName: payload.candidateProfile?.cvFileName,
      cvFileSize: payload.candidateProfile?.cvFileSize,
      cvFileUrl: sanitizeSnapshotUrl(payload.candidateProfile?.cvFileUrl),
      academicRecordFileName: payload.candidateProfile?.academicRecordFileName,
      academicRecordSize: payload.candidateProfile?.academicRecordSize,
      academicRecordUrl: sanitizeSnapshotUrl(payload.candidateProfile?.academicRecordUrl),
    };

    const createdRow = await recruitmentRepository.createApplicationTransaction({
      userId: user.id,
      profileUpdate: {
        firstName: mergedProfile.firstName,
        lastName: mergedProfile.lastName,
        phone: mergedProfile.phone,
        gender: mergedProfile.gender,
        birthDate: mergedProfile.birthDate,
        cityResidence: mergedProfile.cityResidence,
        disabilityDeclaration: mergedProfile.disabilityDeclaration,
        disabilityDetails: mergedProfile.disabilityDetails || null,
        isComplete: true,
        updatedAt: new Date(),
      },
      applicationInsert: {
        id: appId,
        vacancyId: payload.vacancyId,
        candidateId: user.id,
        candidateProfileSnapshot: snapshot as unknown as Record<string, unknown>,
        currentStageIndex: 0,
        status: 'Postulado',
        matchScorePercentage,
      },
      measurementAnswers: reqAnswers,
      documents: docsInput,
    });

    const [hydrated] = await recruitmentRepository.hydrateApplications([createdRow]);

    void sendApplicationReceivedEmail(
      user.email,
      `${mergedProfile.firstName} ${mergedProfile.lastName}`.trim() || user.fullName,
      vac.title
    );

    return { ...hydrated, notes: undefined };
  } catch (err) {
    handleDbError('createApplication', err, 'No se pudo enviar tu postulación.');
  }
}

export async function updateApplicationStageOrStatus(
  id: string,
  input: {
    status?: JobApplication['status'];
    currentStageIndex?: number;
    notes?: string;
  },
  actor?: AuthenticatedUser
): Promise<JobApplication> {
  if (typeof input.notes === 'string' && input.notes.length > 5000) {
    throw new AppError(400, 'Las notas no pueden superar 5000 caracteres.');
  }
  try {
    const existing = await recruitmentRepository.findApplicationById(id);
    if (!existing) {
      throw new AppError(404, 'La postulación no existe.');
    }

    const stagesCount = await recruitmentRepository.countVacancyStages(existing.vacancyId);
    const totalStages = Math.max(2, stagesCount);
    const maxIdx = totalStages - 1;

    let nextStatus = (existing.status as JobApplication['status']) || 'Postulado';
    let nextStageIndex = existing.currentStageIndex;

    if (typeof input.currentStageIndex === 'number' && input.status === undefined) {
      nextStageIndex = Math.max(0, Math.min(maxIdx, input.currentStageIndex));
      if (nextStatus !== 'Descartado') {
        nextStatus = getStatusForStageIndex(nextStageIndex, totalStages);
      }
    } else if (input.status !== undefined) {
      if (!VALID_APPLICATION_STATUSES.includes(input.status)) {
        throw new AppError(400, 'Estado de postulación inválido.');
      }
      nextStatus = input.status;
      if (typeof input.currentStageIndex === 'number') {
        nextStageIndex = Math.max(0, Math.min(maxIdx, input.currentStageIndex));
      } else {
        nextStageIndex = getStageIndexForStatus(nextStatus, totalStages, existing.currentStageIndex);
      }
    }

    const updated = await recruitmentRepository.updateApplication(id, {
      status: nextStatus,
      currentStageIndex: nextStageIndex,
      notes: input.notes !== undefined ? input.notes : existing.notes,
      updatedAt: new Date(),
    });

    const statusChanged = nextStatus !== existing.status;
    if (statusChanged || nextStageIndex !== existing.currentStageIndex) {
      void recordAudit({
        actor,
        action: 'application.stage_changed',
        entityType: 'application',
        entityId: id,
        details: {
          from: { status: existing.status, stage: existing.currentStageIndex },
          to: { status: nextStatus, stage: nextStageIndex },
        },
      });
    }

    if (statusChanged) {
      void (async () => {
        const contact = await getCandidateContact(existing.candidateId);
        const vac = await recruitmentRepository.findVacancyRowById(existing.vacancyId);
        if (contact && vac) {
          await sendApplicationStatusEmail(contact.email, contact.name, vac.title, nextStatus);
        }
      })().catch((e) => console.error('[email] status:', e));
    }

    const [hydrated] = await recruitmentRepository.hydrateApplications([updated]);
    return hydrated;
  } catch (err) {
    handleDbError(
      'updateApplicationStageOrStatus',
      err,
      'No se pudo actualizar la etapa o estado de la postulación.'
    );
  }
}

export async function deleteApplication(
  id: string,
  user: AuthenticatedUser
): Promise<void> {
  try {
    const existing = await recruitmentRepository.findApplicationById(id);
    if (!existing) {
      throw new AppError(404, 'La postulación no existe.');
    }

    if (!isStaffRole(user)) {
      if (existing.candidateId !== user.id) {
        throw new AppError(403, 'No tienes permiso para eliminar esta postulación.');
      }
      if (existing.status !== 'Postulado') {
        throw new AppError(
          400,
          'Solo puedes retirar tu postulación mientras se encuentre en estado Postulado.'
        );
      }
    }

    await recruitmentRepository.deleteApplicationById(id);
    void recordAudit({
      actor: user,
      action: isStaffRole(user) ? 'application.deleted_by_staff' : 'application.withdrawn',
      entityType: 'application',
      entityId: id,
      details: { vacancyId: existing.vacancyId, candidateId: existing.candidateId },
    });
  } catch (err) {
    handleDbError('deleteApplication', err, 'No se pudo eliminar la postulación.');
  }
}

// ---------- Documents ----------

export async function reviewApplicationDocument(
  applicationId: string,
  documentId: string,
  reviewer: AuthenticatedUser,
  input: {
    status: DocumentReviewStatus;
    comentarioRechazo?: string;
  }
): Promise<JobApplication> {
  if (!['Pendiente de revisión', 'Aprobado', 'Rechazado'].includes(input.status)) {
    throw new AppError(400, 'Estado de revisión documental inválido.');
  }

  const comment = (input.comentarioRechazo || '').trim();
  if (input.status === 'Rechazado' && !comment) {
    throw new AppError(
      400,
      'Debes ingresar un comentario obligatorio explicando el motivo del rechazo.'
    );
  }
  if (comment.length > 1000) {
    throw new AppError(400, 'El comentario no puede superar 1000 caracteres.');
  }

  try {
    const app = await recruitmentRepository.findApplicationById(applicationId);
    if (!app) {
      throw new AppError(404, 'La postulación no existe.');
    }

    const doc = await recruitmentRepository.findApplicationDocument(applicationId, documentId);
    if (!doc) {
      throw new AppError(404, 'El documento no fue encontrado en este expediente.');
    }

    await recruitmentRepository.updateApplicationDocumentById(doc.id, {
      status: input.status,
      comentarioRechazo: input.status === 'Rechazado' ? comment : null,
      reviewedByUserId: reviewer.id,
      updatedAt: new Date(),
    });

    void recordAudit({
      actor: reviewer,
      action: 'document.reviewed',
      entityType: 'application_document',
      entityId: doc.id,
      details: { applicationId, documentId, status: input.status, comment: comment || undefined },
    });

    if (input.status === 'Rechazado') {
      void (async () => {
        const contact = await getCandidateContact(app.candidateId);
        const vac = await recruitmentRepository.findVacancyRowById(app.vacancyId);
        if (contact && vac) {
          await sendDocumentRejectedEmail(
            contact.email,
            contact.name,
            vac.title,
            doc.documentName,
            comment
          );
        }
      })().catch((e) => console.error('[email] document:', e));
    }

    const [hydrated] = await recruitmentRepository.hydrateApplications([app]);
    return hydrated;
  } catch (err) {
    handleDbError(
      'reviewApplicationDocument',
      err,
      'No se pudo registrar la revisión del documento.'
    );
  }
}

export async function resubmitApplicationDocument(
  applicationId: string,
  documentId: string,
  user: AuthenticatedUser,
  input: {
    fileName: string;
    fileSize: string;
    fileUrl: string;
    storageProvider?: 'local' | 'google_drive';
  }
): Promise<JobApplication> {
  if (!input.fileName?.trim() || !input.fileUrl?.trim()) {
    throw new AppError(400, 'Debes adjuntar el nuevo archivo para subsanar el documento.');
  }

  try {
    const app = await recruitmentRepository.findApplicationById(applicationId);
    if (!app) {
      throw new AppError(404, 'La postulación no existe.');
    }
    if (app.candidateId !== user.id && !isStaffRole(user)) {
      throw new AppError(403, 'No tienes permiso para modificar este documento.');
    }
    if (app.status === 'Descartado') {
      throw new AppError(
        403,
        'Tu postulación ha sido descartada. Ya no puedes subir ni subsanar documentos.'
      );
    }

    // Validación real del archivo (tipo, tamaño) y sin enlaces externos.
    const validated = validateDocumentFile({ fileName: input.fileName, fileUrl: input.fileUrl });
    if (validated.fileUrl === '#') {
      throw new AppError(400, 'Debes adjuntar el nuevo archivo para subsanar el documento.');
    }
    const fileSize = String(input.fileSize || 'PDF').slice(0, 30);

    const existingDoc = await recruitmentRepository.findApplicationDocument(
      applicationId,
      documentId
    );
    if (existingDoc) {
      await recruitmentRepository.updateApplicationDocumentById(existingDoc.id, {
        fileName: validated.fileName,
        fileSize,
        fileUrl: validated.fileUrl,
        storageProvider: 'local',
        status: 'Pendiente de revisión',
        comentarioRechazo: null,
        resubmittedAt: new Date(),
        updatedAt: new Date(),
      });
    } else {
      // Solo se pueden agregar documentos que la convocatoria realmente solicita.
      const requiredDocs = await recruitmentRepository.findRequiredDocuments(app.vacancyId);
      const reqDoc = requiredDocs.find((d) => d.id === documentId);
      if (!reqDoc) {
        throw new AppError(404, 'Ese documento no forma parte de esta convocatoria.');
      }
      await recruitmentRepository.insertApplicationDocument({
        id: crypto.randomUUID(),
        applicationId,
        documentId,
        documentName: reqDoc.name,
        fileName: validated.fileName,
        fileSize,
        fileUrl: validated.fileUrl,
        storageProvider: 'local',
        status: 'Pendiente de revisión',
        resubmittedAt: new Date(),
      });
    }

    const [hydrated] = await recruitmentRepository.hydrateApplications([app]);
    return isStaffRole(user) ? hydrated : { ...hydrated, notes: undefined };
  } catch (err) {
    handleDbError(
      'resubmitApplicationDocument',
      err,
      'No se pudo subir la subsanación del documento.'
    );
  }
}

export async function getApplicationDocumentFile(
  applicationId: string,
  documentId: string,
  user: AuthenticatedUser
): Promise<{
  fileName: string;
  fileUrl: string;
  mimeType: string;
  buffer: Buffer | null;
}> {
  try {
    const app = await recruitmentRepository.findApplicationById(applicationId);
    if (!app) {
      throw new AppError(404, 'La postulación no existe.');
    }
    if (app.candidateId !== user.id && !isStaffRole(user)) {
      throw new AppError(403, 'No tienes permiso para acceder a este documento.');
    }

    const doc = await recruitmentRepository.findApplicationDocument(applicationId, documentId);
    if (!doc || !doc.fileUrl || doc.fileUrl === '#') {
      throw new AppError(404, 'El archivo solicitado no está disponible.');
    }

    if (doc.fileUrl.startsWith('data:')) {
      const match = /^data:([^;]+);base64,(.+)$/.exec(doc.fileUrl);
      if (!match) {
        throw new AppError(400, 'Formato de archivo inválido.');
      }
      const rawMime = match[1].toLowerCase().trim();
      const mimeType = ALLOWED_INLINE_DOCUMENT_MIMES.has(rawMime)
        ? rawMime === 'image/jpg'
          ? 'image/jpeg'
          : rawMime
        : 'application/octet-stream';
      return {
        fileName: doc.fileName,
        fileUrl: doc.fileUrl,
        mimeType,
        buffer: Buffer.from(match[2], 'base64'),
      };
    }

    // Enlaces externos ya no se sirven ni se redirigen (evita phishing hacia RR. HH.).
    return {
      fileName: doc.fileName,
      fileUrl: '#',
      mimeType: 'application/octet-stream',
      buffer: null,
    };
  } catch (err) {
    handleDbError(
      'getApplicationDocumentFile',
      err,
      'No se pudo recuperar el archivo del documento.'
    );
  }
}

// ---------- Exams & Submissions ----------

export async function getVacancyExams(
  vacancyId: string,
  user?: AuthenticatedUser | null
): Promise<VacancyExam[]> {
  try {
    const vac = await recruitmentRepository.findVacancyRowById(vacancyId);
    if (!vac) {
      throw new AppError(404, 'La convocatoria no existe.');
    }

    const staff = isStaffRole(user);
    const examsMap = await recruitmentRepository.hydrateExamsForVacancies([vacancyId], staff);
    const allExams = examsMap.get(vacancyId) || [];

    if (staff) return allExams;
    if (!user) return allExams.map((ex) => ({ ...ex, questions: [] }));

    if (vac.examAccessMode === 'admin_enabled_only') {
      if (!user) return [];
      const app = await recruitmentRepository.findApplicationByVacancyAndCandidate(
        vacancyId,
        user.id
      );
      if (!app || app.status === 'Descartado') return [];
      return allExams.filter((ex) => ex.isEnabled);
    }

    return allExams;
  } catch (err) {
    handleDbError('getVacancyExams', err, 'No se pudieron obtener las evaluaciones.');
  }
}

export async function replaceVacancyExams(
  vacancyId: string,
  exams: VacancyExam[],
  examAccessMode?: Vacancy['examAccessMode']
): Promise<VacancyExam[]> {
  try {
    const ok = await recruitmentRepository.replaceVacancyExams(
      vacancyId,
      exams,
      examAccessMode
    );
    if (!ok) {
      throw new AppError(404, 'La convocatoria no existe.');
    }
    const examsMap = await recruitmentRepository.hydrateExamsForVacancies([vacancyId], true);
    return examsMap.get(vacancyId) || [];
  } catch (err) {
    handleDbError('replaceVacancyExams', err, 'No se pudieron guardar las evaluaciones.');
  }
}

export async function submitExam(
  applicationId: string,
  examId: string,
  user: AuthenticatedUser,
  input: {
    answers: Array<{
      questionId: string;
      selectedOptionIndexes?: number[];
      textAnswer?: string;
    }>;
    warningsCount?: number;
    autoSubmittedByWarnings?: boolean;
  }
): Promise<ExamSubmission> {
  try {
    const app = await recruitmentRepository.findApplicationById(applicationId);
    if (!app) {
      throw new AppError(404, 'La postulación no existe.');
    }
    if (app.candidateId !== user.id && !isStaffRole(user)) {
      throw new AppError(403, 'No tienes permiso para rendir evaluaciones en esta postulación.');
    }
    if (app.status === 'Descartado') {
      throw new AppError(
        403,
        'Tu postulación ha finalizado (Descartado). No puedes enviar evaluaciones.'
      );
    }

    const vac = await recruitmentRepository.findVacancyRowById(app.vacancyId);
    const exam = await recruitmentRepository.findExamInVacancy(examId, app.vacancyId);
    if (!exam) {
      throw new AppError(404, 'La evaluación no pertenece a esta convocatoria.');
    }
    if (vac?.examAccessMode === 'admin_enabled_only' && !exam.isEnabled) {
      throw new AppError(403, 'Esta evaluación aún no está habilitada por RR. HH.');
    }

    const existingSub = await recruitmentRepository.findSubmissionByApplicationAndExam(
      applicationId,
      examId
    );
    if (existingSub) {
      throw new AppError(409, 'Ya enviaste tus respuestas para esta evaluación.');
    }

    const { questions, optionsByQ } =
      await recruitmentRepository.findQuestionsAndOptionsByExamId(examId);

    const graded = gradeExamSubmissionAnswers({
      questions,
      optionsByQ,
      inputAnswers: Array.isArray(input.answers) ? input.answers : [],
      warningsCountInput: input.warningsCount,
      autoSubmittedInput: input.autoSubmittedByWarnings,
    });

    const submissionId = crypto.randomUUID();
    await recruitmentRepository.createExamSubmission({
      submissionId,
      applicationId,
      examId,
      examTitle: exam.title,
      totalScore: graded.totalScore,
      maxScore: graded.maxScore,
      needsManualReview: graded.needsManualReview,
      warningsCount: graded.warningsCount,
      autoSubmittedByWarnings: graded.autoSubmittedByWarnings,
      gradedAnswers: graded.gradedAnswers,
    });

    return {
      id: submissionId,
      examId,
      examTitle: exam.title,
      answers: graded.gradedAnswers.map((ga) => ({
        questionId: ga.questionId,
        ...(ga.selectedOptionIndexes.length
          ? { selectedOptionIndexes: ga.selectedOptionIndexes }
          : {}),
        ...(ga.textAnswer !== null ? { textAnswer: ga.textAnswer } : {}),
        pointsAwarded: ga.pointsAwarded,
      })),
      totalScore: graded.totalScore,
      maxScore: graded.maxScore,
      needsManualReview: graded.needsManualReview,
      warningsCount: graded.warningsCount,
      autoSubmittedByWarnings: graded.autoSubmittedByWarnings,
    };
  } catch (err) {
    handleDbError('submitExam', err, 'No se pudo enviar y calificar la evaluación.');
  }
}

export async function gradeSubmission(
  submissionId: string,
  scores: Record<string, number>,
  actor?: AuthenticatedUser
): Promise<ExamSubmission> {
  try {
    const sub = await recruitmentRepository.findSubmissionById(submissionId);
    if (!sub) {
      throw new AppError(404, 'No se encontró la entrega de evaluación.');
    }

    const { totalScore, updatedAnswers } = await recruitmentRepository.applyManualGrading({
      submissionId,
      examId: sub.examId,
      scores,
    });

    void recordAudit({
      actor,
      action: 'exam.graded',
      entityType: 'exam_submission',
      entityId: submissionId,
      details: { totalScore, maxScore: sub.maxScore },
    });

    return {
      id: sub.id,
      examId: sub.examId,
      examTitle: sub.examTitle,
      answers: updatedAnswers,
      totalScore,
      maxScore: sub.maxScore,
      needsManualReview: false,
      warningsCount: sub.warningsCount,
      autoSubmittedByWarnings: sub.autoSubmittedByWarnings,
    };
  } catch (err) {
    handleDbError('gradeSubmission', err, 'No se pudo guardar la calificación.');
  }
}
