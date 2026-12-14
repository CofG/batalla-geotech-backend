import crypto from 'node:crypto';
import { and, asc, desc, eq, inArray, sql } from 'drizzle-orm';
import { db } from '../db/index.ts';
import {
  applicationDocuments,
  applicationMeasurementAnswers,
  candidateProfiles,
  examQuestionOptions,
  examQuestions,
  examSubmissionAnswers,
  examSubmissionSelectedOptions,
  examSubmissions,
  jobApplications,
  measurementRequirements,
  vacancies,
  vacancyBenefits,
  vacancyExams,
  vacancyRequiredDocuments,
  vacancyRequirements,
  vacancyStages,
  vacancyTemplates,
} from '../db/schema.ts';
import type {
  CandidateProfile,
  DocumentReviewStatus,
  ExamQuestion,
  ExamSubmission,
  JobApplication,
  UploadedDocument,
  Vacancy,
  VacancyExam,
  VacancyTemplate,
} from '../types/recruitment.ts';

export type DbTx = Parameters<Parameters<typeof db.transaction>[0]>[0];
export type VacancyRow = typeof vacancies.$inferSelect;
export type VacancyTemplateRow = typeof vacancyTemplates.$inferSelect;
export type ApplicationRow = typeof jobApplications.$inferSelect;
export type ExamQuestionRow = typeof examQuestions.$inferSelect;
export type ExamOptionRow = typeof examQuestionOptions.$inferSelect;

export const recruitmentRepository = {
  // ---------- Vacancies ----------

  async findVacancyRows(onlyActive: boolean): Promise<VacancyRow[]> {
    return onlyActive
      ? db
          .select()
          .from(vacancies)
          .where(eq(vacancies.status, 'activa'))
          .orderBy(desc(vacancies.createdAt))
      : db.select().from(vacancies).orderBy(desc(vacancies.createdAt));
  },

  async findVacancyRowById(id: string): Promise<VacancyRow | undefined> {
    const [row] = await db.select().from(vacancies).where(eq(vacancies.id, id)).limit(1);
    return row;
  },

  async hydrateExamsForVacancies(
    vacancyIds: string[],
    includeCorrectAnswers: boolean
  ): Promise<Map<string, VacancyExam[]>> {
    const map = new Map<string, VacancyExam[]>();
    if (!vacancyIds.length) return map;

    const examRows = await db
      .select()
      .from(vacancyExams)
      .where(inArray(vacancyExams.vacancyId, vacancyIds))
      .orderBy(asc(vacancyExams.sortOrder), asc(vacancyExams.createdAt));

    if (!examRows.length) return map;

    const examIds = examRows.map((e) => e.id);
    const qRows = await db
      .select()
      .from(examQuestions)
      .where(inArray(examQuestions.examId, examIds))
      .orderBy(asc(examQuestions.sortOrder));

    const qIds = qRows.map((q) => q.id);
    const optRows = qIds.length
      ? await db
          .select()
          .from(examQuestionOptions)
          .where(inArray(examQuestionOptions.questionId, qIds))
          .orderBy(asc(examQuestionOptions.sortOrder))
      : [];

    const optionsByQ = new Map<string, ExamOptionRow[]>();
    for (const opt of optRows) {
      const arr = optionsByQ.get(opt.questionId) || [];
      arr.push(opt);
      optionsByQ.set(opt.questionId, arr);
    }

    const questionsByExam = new Map<string, ExamQuestion[]>();
    for (const q of qRows) {
      const qOpts = optionsByQ.get(q.id) || [];
      const options = qOpts.map((o) => o.label);
      const correctOptionIndexes = qOpts
        .map((o, idx) => (o.isCorrect ? idx : -1))
        .filter((idx) => idx >= 0);

      const mapped: ExamQuestion = {
        id: q.id,
        text: q.text,
        type: (q.type as ExamQuestion['type']) || 'open_text',
        points: q.points,
        ...(options.length > 0 ? { options } : {}),
        ...(includeCorrectAnswers && options.length > 0 ? { correctOptionIndexes } : {}),
      };

      const arr = questionsByExam.get(q.examId) || [];
      arr.push(mapped);
      questionsByExam.set(q.examId, arr);
    }

    for (const ex of examRows) {
      const arr = map.get(ex.vacancyId) || [];
      arr.push({
        id: ex.id,
        title: ex.title,
        description: ex.description || undefined,
        isEnabled: ex.isEnabled,
        questions: questionsByExam.get(ex.id) || [],
      });
      map.set(ex.vacancyId, arr);
    }

    return map;
  },

  async hydrateVacancies(
    rows: VacancyRow[],
    includeCorrectAnswers: boolean
  ): Promise<Vacancy[]> {
    if (!rows.length) return [];
    const ids = rows.map((r) => r.id);

    const [reqRows, benRows, stageRows, docRows, measRows, examsMap] = await Promise.all([
      db
        .select()
        .from(vacancyRequirements)
        .where(inArray(vacancyRequirements.vacancyId, ids))
        .orderBy(asc(vacancyRequirements.sortOrder)),
      db
        .select()
        .from(vacancyBenefits)
        .where(inArray(vacancyBenefits.vacancyId, ids))
        .orderBy(asc(vacancyBenefits.sortOrder)),
      db
        .select()
        .from(vacancyStages)
        .where(inArray(vacancyStages.vacancyId, ids))
        .orderBy(asc(vacancyStages.sortOrder)),
      db
        .select()
        .from(vacancyRequiredDocuments)
        .where(inArray(vacancyRequiredDocuments.vacancyId, ids))
        .orderBy(asc(vacancyRequiredDocuments.sortOrder)),
      db
        .select()
        .from(measurementRequirements)
        .where(inArray(measurementRequirements.vacancyId, ids))
        .orderBy(asc(measurementRequirements.sortOrder)),
      this.hydrateExamsForVacancies(ids, includeCorrectAnswers),
    ]);

    const group = <T extends { vacancyId: string }>(items: T[]) => {
      const map = new Map<string, T[]>();
      for (const item of items) {
        const list = map.get(item.vacancyId) || [];
        list.push(item);
        map.set(item.vacancyId, list);
      }
      return map;
    };

    const reqByV = group(reqRows);
    const benByV = group(benRows);
    const stageByV = group(stageRows);
    const docByV = group(docRows);
    const measByV = group(measRows);

    return rows.map((v) => ({
      id: v.id,
      title: v.title,
      area: v.area,
      location: v.location,
      workType: (v.workType as Vacancy['workType']) || 'Híbrido',
      contractType: (v.contractType as Vacancy['contractType']) || 'Tiempo Completo',
      description: v.description,
      aboutCompany: v.aboutCompany,
      aboutCompanyImage: v.aboutCompanyImage || undefined,
      examAccessMode:
        v.examAccessMode === 'admin_enabled_only' ? 'admin_enabled_only' : 'all_first_stage',
      status: (v.status as Vacancy['status']) || 'activa',
      companyName: v.companyName,
      companyLogo: v.companyLogo || undefined,
      createdAt: v.createdAt.toISOString(),
      updatedAt: v.updatedAt.toISOString(),
      requirements: (reqByV.get(v.id) || []).map((r) => r.text),
      benefits: (benByV.get(v.id) || []).map((b) => b.text),
      selectionProcess: (stageByV.get(v.id) || []).map((s) => s.name),
      requiredDocuments: (docByV.get(v.id) || []).map((d) => ({
        id: d.id,
        name: d.name,
        isMandatory: d.isMandatory,
      })),
      measurementRequirements: (measByV.get(v.id) || []).map((m) => ({
        id: m.id,
        vacancyId: m.vacancyId,
        skillName: m.skillName,
        category: (m.category as Vacancy['measurementRequirements'][number]['category']) || 'tecnica',
        description: m.description || undefined,
        minScoreExpected: m.minScoreExpected,
        isMandatory: m.isMandatory,
      })),
      exams: examsMap.get(v.id) || [],
    }));
  },

  /**
   * Sincroniza los exámenes de una convocatoria SIN borrar los ya existentes.
   * Antes se borraban todos y se recreaban, y por la eliminación en cascada se perdían
   * TODAS las respuestas que los postulantes ya habían enviado. Ahora:
   *  - exámenes/preguntas que siguen existiendo -> se actualizan (se conservan las respuestas)
   *  - nuevos -> se insertan
   *  - los que RR. HH. quitó -> se eliminan (solo esos)
   */
  async replaceVacancyExamsInTx(tx: DbTx, vacancyId: string, exams: VacancyExam[]) {
    const VALID_TYPES = ['single_choice', 'multiple_choice', 'open_text'];
    const existingExams = await tx
      .select({ id: vacancyExams.id })
      .from(vacancyExams)
      .where(eq(vacancyExams.vacancyId, vacancyId));
    const existingExamIds = new Set(existingExams.map((e) => e.id));
    const keptExamIds = new Set<string>();

    for (let exIdx = 0; exIdx < exams.length; exIdx++) {
      const ex = exams[exIdx];
      const requestedId = ex.id?.trim();
      const isExisting = Boolean(requestedId && existingExamIds.has(requestedId));

      let examId: string;
      const examValues = {
        title: (ex.title?.trim() || `Evaluación ${exIdx + 1}`).slice(0, 200),
        description: ex.description?.trim().slice(0, 5000) || null,
        isEnabled: typeof ex.isEnabled === 'boolean' ? ex.isEnabled : true,
        sortOrder: exIdx,
      };

      if (isExisting) {
        examId = requestedId!;
        await tx.update(vacancyExams).set(examValues).where(eq(vacancyExams.id, examId));
      } else {
        // Si el id enviado ya pertenece a OTRA convocatoria, se genera uno nuevo.
        let candidateId = requestedId || crypto.randomUUID();
        if (requestedId) {
          const [clash] = await tx
            .select({ id: vacancyExams.id })
            .from(vacancyExams)
            .where(eq(vacancyExams.id, requestedId))
            .limit(1);
          if (clash) candidateId = crypto.randomUUID();
        }
        examId = candidateId;
        await tx.insert(vacancyExams).values({ id: examId, vacancyId, ...examValues });
      }
      keptExamIds.add(examId);

      const existingQuestions = isExisting
        ? await tx
            .select({ id: examQuestions.id })
            .from(examQuestions)
            .where(eq(examQuestions.examId, examId))
        : [];
      const existingQIds = new Set(existingQuestions.map((q) => q.id));
      const keptQIds = new Set<string>();

      const questions = Array.isArray(ex.questions) ? ex.questions : [];
      for (let qIdx = 0; qIdx < questions.length; qIdx++) {
        const q = questions[qIdx];
        const qRequestedId = q.id?.trim();
        const qType = VALID_TYPES.includes(q.type) ? q.type : 'open_text';
        const qValues = {
          text: (q.text?.trim() || 'Pregunta sin texto').slice(0, 5000),
          type: qType,
          points: Math.max(1, Math.min(1000, Number(q.points || 10))),
          sortOrder: qIdx,
        };

        let questionId: string;
        if (qRequestedId && existingQIds.has(qRequestedId)) {
          questionId = qRequestedId;
          await tx.update(examQuestions).set(qValues).where(eq(examQuestions.id, questionId));
          // Las opciones se recrean; las respuestas guardan el índice elegido (optionIndex).
          await tx.delete(examQuestionOptions).where(eq(examQuestionOptions.questionId, questionId));
        } else {
          let newId = qRequestedId || crypto.randomUUID();
          if (qRequestedId) {
            const [clash] = await tx
              .select({ id: examQuestions.id })
              .from(examQuestions)
              .where(eq(examQuestions.id, qRequestedId))
              .limit(1);
            if (clash) newId = crypto.randomUUID();
          }
          questionId = newId;
          await tx.insert(examQuestions).values({ id: questionId, examId, ...qValues });
        }
        keptQIds.add(questionId);

        const options = Array.isArray(q.options) ? q.options : [];
        const correctSet = new Set(
          Array.isArray(q.correctOptionIndexes) ? q.correctOptionIndexes : []
        );
        if (options.length > 0 && qType !== 'open_text') {
          await tx.insert(examQuestionOptions).values(
            options.map((label, optIdx) => ({
              id: crypto.randomUUID(),
              questionId,
              label: (String(label ?? '').trim() || `Opción ${optIdx + 1}`).slice(0, 1000),
              isCorrect: correctSet.has(optIdx),
              sortOrder: optIdx,
            }))
          );
        }
      }

      // Eliminar solo las preguntas que RR. HH. quitó de este examen.
      const removedQIds = [...existingQIds].filter((id) => !keptQIds.has(id));
      if (removedQIds.length) {
        await tx.delete(examQuestions).where(inArray(examQuestions.id, removedQIds));
      }
    }

    // Eliminar solo los exámenes que RR. HH. quitó de la convocatoria.
    const removedExamIds = [...existingExamIds].filter((id) => !keptExamIds.has(id));
    if (removedExamIds.length) {
      await tx.delete(vacancyExams).where(inArray(vacancyExams.id, removedExamIds));
    }
  },

  async replaceVacancyChildrenInTx(
    tx: DbTx,
    vacancyId: string,
    payload: Partial<Vacancy>,
    stagesToSave?: string[]
  ) {
    if (Array.isArray(payload.requirements)) {
      await tx.delete(vacancyRequirements).where(eq(vacancyRequirements.vacancyId, vacancyId));
      const cleaned = payload.requirements.map((t) => t.trim()).filter(Boolean);
      if (cleaned.length) {
        await tx.insert(vacancyRequirements).values(
          cleaned.map((text, idx) => ({
            id: crypto.randomUUID(),
            vacancyId,
            text,
            sortOrder: idx,
          }))
        );
      }
    }

    if (Array.isArray(payload.benefits)) {
      await tx.delete(vacancyBenefits).where(eq(vacancyBenefits.vacancyId, vacancyId));
      const cleaned = payload.benefits.map((t) => t.trim()).filter(Boolean);
      if (cleaned.length) {
        await tx.insert(vacancyBenefits).values(
          cleaned.map((text, idx) => ({
            id: crypto.randomUUID(),
            vacancyId,
            text,
            sortOrder: idx,
          }))
        );
      }
    }

    if (stagesToSave) {
      await tx.delete(vacancyStages).where(eq(vacancyStages.vacancyId, vacancyId));
      await tx.insert(vacancyStages).values(
        stagesToSave.map((name, idx) => ({
          id: crypto.randomUUID(),
          vacancyId,
          name,
          sortOrder: idx,
          isBaseStage: idx < 2,
        }))
      );
    }

    if (Array.isArray(payload.requiredDocuments)) {
      await tx
        .delete(vacancyRequiredDocuments)
        .where(eq(vacancyRequiredDocuments.vacancyId, vacancyId));
      const cleanedDocs = payload.requiredDocuments.filter((d) => d.name?.trim());
      if (cleanedDocs.length) {
        await tx.insert(vacancyRequiredDocuments).values(
          cleanedDocs.map((d, idx) => ({
            id: d.id?.trim() || crypto.randomUUID(),
            vacancyId,
            name: d.name.trim(),
            isMandatory: Boolean(d.isMandatory),
            sortOrder: idx,
          }))
        );
      }
    }

    if (Array.isArray(payload.measurementRequirements)) {
      await tx
        .delete(measurementRequirements)
        .where(eq(measurementRequirements.vacancyId, vacancyId));
      const cleanedMeas = payload.measurementRequirements.filter((m) => m.skillName?.trim());
      if (cleanedMeas.length) {
        await tx.insert(measurementRequirements).values(
          cleanedMeas.map((m, idx) => ({
            id: m.id?.trim() || crypto.randomUUID(),
            vacancyId,
            skillName: m.skillName.trim(),
            category: m.category || 'tecnica',
            description: m.description?.trim() || null,
            minScoreExpected: Math.max(0, Math.min(5, Number(m.minScoreExpected ?? 3))),
            isMandatory: Boolean(m.isMandatory),
            sortOrder: idx,
          }))
        );
      }
    }

    if (Array.isArray(payload.exams)) {
      await this.replaceVacancyExamsInTx(tx, vacancyId, payload.exams);
    }
  },

  async insertVacancyWithChildren(
    vacancyValues: typeof vacancies.$inferInsert,
    children: Partial<Vacancy>,
    stagesToSave: string[]
  ): Promise<void> {
    await db.transaction(async (tx) => {
      await tx.insert(vacancies).values(vacancyValues);
      await this.replaceVacancyChildrenInTx(tx, vacancyValues.id, children, stagesToSave);
    });
  },

  async updateVacancyWithChildren(params: {
    id: string;
    buildUpdates: (existing: VacancyRow) => Partial<typeof vacancies.$inferInsert>;
    children: Partial<Vacancy>;
    resolveStages?: (payloadStages: string[] | undefined) => string[] | undefined;
  }): Promise<boolean> {
    return db.transaction(async (tx) => {
      const [existing] = await tx
        .select()
        .from(vacancies)
        .where(eq(vacancies.id, params.id))
        .limit(1);
      if (!existing) return false;

      await tx.update(vacancies).set(params.buildUpdates(existing)).where(eq(vacancies.id, params.id));

      const stagesToSave = params.resolveStages
        ? params.resolveStages(params.children.selectionProcess)
        : undefined;
      await this.replaceVacancyChildrenInTx(tx, params.id, params.children, stagesToSave);
      return true;
    });
  },

  async deleteVacancyById(id: string): Promise<boolean> {
    const deleted = await db
      .delete(vacancies)
      .where(eq(vacancies.id, id))
      .returning({ id: vacancies.id });
    return deleted.length > 0;
  },

  async countVacancyStages(vacancyId: string): Promise<number> {
    const stages = await db
      .select({ id: vacancyStages.id })
      .from(vacancyStages)
      .where(eq(vacancyStages.vacancyId, vacancyId));
    return stages.length;
  },

  async findMeasurementRequirements(vacancyId: string) {
    return db
      .select()
      .from(measurementRequirements)
      .where(eq(measurementRequirements.vacancyId, vacancyId));
  },

  // ---------- Templates ----------

  async findAllTemplateRows(): Promise<VacancyTemplateRow[]> {
    return db.select().from(vacancyTemplates).orderBy(desc(vacancyTemplates.createdAt));
  },

  async findTemplateRowById(id: string): Promise<VacancyTemplateRow | undefined> {
    const [row] = await db
      .select()
      .from(vacancyTemplates)
      .where(eq(vacancyTemplates.id, id))
      .limit(1);
    return row;
  },

  async insertTemplate(values: typeof vacancyTemplates.$inferInsert): Promise<VacancyTemplateRow> {
    const [row] = await db.insert(vacancyTemplates).values(values).returning();
    return row;
  },

  async updateTemplateById(
    id: string,
    values: Partial<typeof vacancyTemplates.$inferInsert>
  ): Promise<VacancyTemplateRow> {
    const [row] = await db
      .update(vacancyTemplates)
      .set(values)
      .where(eq(vacancyTemplates.id, id))
      .returning();
    return row;
  },

  async deleteTemplateById(id: string): Promise<boolean> {
    const deleted = await db
      .delete(vacancyTemplates)
      .where(eq(vacancyTemplates.id, id))
      .returning({ id: vacancyTemplates.id });
    return deleted.length > 0;
  },

  // ---------- Applications ----------

  async hydrateApplications(appRows: ApplicationRow[]): Promise<JobApplication[]> {
    if (!appRows.length) return [];
    const appIds = appRows.map((a) => a.id);

    const [measRows, docRows, subRows] = await Promise.all([
      db
        .select()
        .from(applicationMeasurementAnswers)
        .where(inArray(applicationMeasurementAnswers.applicationId, appIds)),
      // RENDIMIENTO: no se trae el contenido del archivo (file_url puede pesar varios MB
      // en base64). Solo se calcula si es un archivo embebido o un marcador.
      db
        .select({
          id: applicationDocuments.id,
          applicationId: applicationDocuments.applicationId,
          documentId: applicationDocuments.documentId,
          documentName: applicationDocuments.documentName,
          fileName: applicationDocuments.fileName,
          fileSize: applicationDocuments.fileSize,
          isEmbedded: sql<boolean>`left(${applicationDocuments.fileUrl}, 5) = 'data:'`,
          storageProvider: applicationDocuments.storageProvider,
          status: applicationDocuments.status,
          comentarioRechazo: applicationDocuments.comentarioRechazo,
          resubmittedAt: applicationDocuments.resubmittedAt,
        })
        .from(applicationDocuments)
        .where(inArray(applicationDocuments.applicationId, appIds)),
      db
        .select()
        .from(examSubmissions)
        .where(inArray(examSubmissions.applicationId, appIds))
        .orderBy(asc(examSubmissions.submittedAt)),
    ]);

    const subIds = subRows.map((s) => s.id);
    const subAnsRows = subIds.length
      ? await db
          .select()
          .from(examSubmissionAnswers)
          .where(inArray(examSubmissionAnswers.submissionId, subIds))
      : [];

    const subAnsIds = subAnsRows.map((a) => a.id);
    const selOptRows = subAnsIds.length
      ? await db
          .select()
          .from(examSubmissionSelectedOptions)
          .where(inArray(examSubmissionSelectedOptions.submissionAnswerId, subAnsIds))
      : [];

    const selByAns = new Map<string, number[]>();
    for (const s of selOptRows) {
      const arr = selByAns.get(s.submissionAnswerId) || [];
      arr.push(s.optionIndex);
      selByAns.set(s.submissionAnswerId, arr);
    }

    const ansBySub = new Map<string, typeof subAnsRows>();
    for (const a of subAnsRows) {
      const arr = ansBySub.get(a.submissionId) || [];
      arr.push(a);
      ansBySub.set(a.submissionId, arr);
    }

    const subsByApp = new Map<string, ExamSubmission[]>();
    for (const s of subRows) {
      const answers = (ansBySub.get(s.id) || []).map((a) => {
        const selectedOptionIndexes = selByAns.get(a.id);
        return {
          questionId: a.questionId,
          ...(selectedOptionIndexes?.length
            ? { selectedOptionIndexes: selectedOptionIndexes.sort((x, y) => x - y) }
            : {}),
          ...(a.textAnswer !== null && a.textAnswer !== undefined
            ? { textAnswer: a.textAnswer }
            : {}),
          pointsAwarded: a.pointsAwarded,
        };
      });

      const list = subsByApp.get(s.applicationId) || [];
      list.push({
        id: s.id,
        examId: s.examId,
        examTitle: s.examTitle,
        answers,
        totalScore: s.totalScore,
        maxScore: s.maxScore,
        needsManualReview: s.needsManualReview,
        warningsCount: s.warningsCount,
        autoSubmittedByWarnings: s.autoSubmittedByWarnings,
      });
      subsByApp.set(s.applicationId, list);
    }

    const measByApp = new Map<string, typeof measRows>();
    for (const m of measRows) {
      const arr = measByApp.get(m.applicationId) || [];
      arr.push(m);
      measByApp.set(m.applicationId, arr);
    }

    const docsByApp = new Map<string, UploadedDocument[]>();
    for (const d of docRows) {
      const arr = docsByApp.get(d.applicationId) || [];
      // Archivos embebidos se sirven por la API (con control de permisos).
      // Enlaces externos antiguos ya no se exponen ('#' = sin vista previa).
      const safeUrl = d.isEmbedded
        ? `/api/applications/${encodeURIComponent(d.applicationId)}/documents/${encodeURIComponent(d.documentId)}/file`
        : '#';
      arr.push({
        id: d.id,
        documentId: d.documentId,
        documentName: d.documentName,
        fileName: d.fileName,
        fileSize: d.fileSize,
        fileUrl: safeUrl,
        storageProvider: d.storageProvider === 'google_drive' ? 'google_drive' : 'local',
        status: (d.status as DocumentReviewStatus) || 'Pendiente de revisión',
        comentarioRechazo: d.comentarioRechazo || undefined,
        resubmittedAt: d.resubmittedAt ? d.resubmittedAt.toISOString() : undefined,
      });
      docsByApp.set(d.applicationId, arr);
    }

    return appRows.map((a) => {
      const snapshot = a.candidateProfileSnapshot as unknown as CandidateProfile;
      const docs = docsByApp.get(a.id) || snapshot.uploadedDocuments || [];
      return {
        id: a.id,
        vacancyId: a.vacancyId,
        candidateId: a.candidateId,
        candidateProfile: {
          ...snapshot,
          uploadedDocuments: docs,
        },
        submittedAt: a.submittedAt.toISOString(),
        currentStageIndex: a.currentStageIndex,
        status: (a.status as JobApplication['status']) || 'Postulado',
        matchScorePercentage: a.matchScorePercentage,
        notes: a.notes || undefined,
        answers: (measByApp.get(a.id) || []).map((m) => ({
          requirementId: m.requirementId,
          skillName: m.skillName,
          score: m.score,
        })),
        examSubmissions: subsByApp.get(a.id) || [],
      };
    });
  },

  /**
   * Lista postulaciones. limit/offset son OPCIONALES: si no se envían, se devuelve todo
   * (comportamiento anterior, el frontend actual no cambia).
   */
  async findApplicationRows(params: {
    staff: boolean;
    userId: string;
    vacancyId?: string;
    limit?: number;
    offset?: number;
  }): Promise<ApplicationRow[]> {
    const conditions = [];
    if (!params.staff) conditions.push(eq(jobApplications.candidateId, params.userId));
    if (params.vacancyId) conditions.push(eq(jobApplications.vacancyId, params.vacancyId));

    const base = db
      .select()
      .from(jobApplications)
      .where(conditions.length ? and(...conditions) : undefined)
      .orderBy(desc(jobApplications.submittedAt))
      .$dynamic();

    if (params.limit !== undefined) base.limit(params.limit);
    if (params.offset !== undefined) base.offset(params.offset);
    return base;
  },

  async findApplicationById(id: string): Promise<ApplicationRow | undefined> {
    const [row] = await db
      .select()
      .from(jobApplications)
      .where(eq(jobApplications.id, id))
      .limit(1);
    return row;
  },

  async findApplicationByVacancyAndCandidate(vacancyId: string, candidateId: string) {
    const [row] = await db
      .select({ id: jobApplications.id, status: jobApplications.status })
      .from(jobApplications)
      .where(
        and(
          eq(jobApplications.vacancyId, vacancyId),
          eq(jobApplications.candidateId, candidateId)
        )
      )
      .limit(1);
    return row;
  },

  async createApplicationTransaction(params: {
    userId: string;
    profileUpdate: Partial<typeof candidateProfiles.$inferInsert>;
    applicationInsert: typeof jobApplications.$inferInsert;
    measurementAnswers: Array<{ requirementId: string; skillName: string; score: number }>;
    documents: UploadedDocument[];
  }): Promise<ApplicationRow> {
    return db.transaction(async (tx) => {
      await tx
        .update(candidateProfiles)
        .set(params.profileUpdate)
        .where(eq(candidateProfiles.userId, params.userId));

      const [inserted] = await tx
        .insert(jobApplications)
        .values(params.applicationInsert)
        .returning();

      if (params.measurementAnswers.length) {
        await tx.insert(applicationMeasurementAnswers).values(
          params.measurementAnswers.map((a) => ({
            id: crypto.randomUUID(),
            applicationId: params.applicationInsert.id,
            requirementId: a.requirementId,
            skillName: a.skillName,
            score: Math.max(0, Math.min(5, Number(a.score || 0))),
          }))
        );
      }

      if (params.documents.length) {
        await tx.insert(applicationDocuments).values(
          params.documents.map((d) => ({
            id: crypto.randomUUID(),
            applicationId: params.applicationInsert.id,
            documentId: d.documentId,
            documentName: d.documentName,
            fileName: d.fileName,
            fileSize: d.fileSize || 'PDF',
            fileUrl: d.fileUrl || '#',
            storageProvider: d.storageProvider === 'google_drive' ? 'google_drive' : 'local',
            status: 'Pendiente de revisión',
          }))
        );
      }

      return inserted;
    });
  },

  async updateApplication(
    id: string,
    values: Partial<typeof jobApplications.$inferInsert>
  ): Promise<ApplicationRow> {
    const [row] = await db
      .update(jobApplications)
      .set(values)
      .where(eq(jobApplications.id, id))
      .returning();
    return row;
  },

  async deleteApplicationById(id: string): Promise<void> {
    await db.delete(jobApplications).where(eq(jobApplications.id, id));
  },

  // ---------- Documents ----------

  async findRequiredDocuments(vacancyId: string) {
    return db
      .select({
        id: vacancyRequiredDocuments.id,
        name: vacancyRequiredDocuments.name,
        isMandatory: vacancyRequiredDocuments.isMandatory,
      })
      .from(vacancyRequiredDocuments)
      .where(eq(vacancyRequiredDocuments.vacancyId, vacancyId));
  },

  async findApplicationDocument(applicationId: string, documentId: string) {
    const [row] = await db
      .select()
      .from(applicationDocuments)
      .where(
        and(
          eq(applicationDocuments.applicationId, applicationId),
          eq(applicationDocuments.documentId, documentId)
        )
      )
      .limit(1);
    return row;
  },

  async updateApplicationDocumentById(
    id: string,
    values: Partial<typeof applicationDocuments.$inferInsert>
  ): Promise<void> {
    await db.update(applicationDocuments).set(values).where(eq(applicationDocuments.id, id));
  },

  async insertApplicationDocument(
    values: typeof applicationDocuments.$inferInsert
  ): Promise<void> {
    await db.insert(applicationDocuments).values(values);
  },

  // ---------- Exams & Submissions ----------

  async replaceVacancyExams(
    vacancyId: string,
    exams: VacancyExam[],
    examAccessMode?: Vacancy['examAccessMode']
  ): Promise<boolean> {
    return db.transaction(async (tx) => {
      const [vac] = await tx
        .select({ id: vacancies.id })
        .from(vacancies)
        .where(eq(vacancies.id, vacancyId))
        .limit(1);
      if (!vac) return false;

      if (examAccessMode === 'all_first_stage' || examAccessMode === 'admin_enabled_only') {
        await tx
          .update(vacancies)
          .set({ examAccessMode, updatedAt: new Date() })
          .where(eq(vacancies.id, vacancyId));
      }

      await this.replaceVacancyExamsInTx(tx, vacancyId, exams);
      return true;
    });
  },

  async findExamInVacancy(examId: string, vacancyId: string) {
    const [row] = await db
      .select()
      .from(vacancyExams)
      .where(and(eq(vacancyExams.id, examId), eq(vacancyExams.vacancyId, vacancyId)))
      .limit(1);
    return row;
  },

  async findSubmissionByApplicationAndExam(applicationId: string, examId: string) {
    const [row] = await db
      .select({ id: examSubmissions.id })
      .from(examSubmissions)
      .where(
        and(
          eq(examSubmissions.applicationId, applicationId),
          eq(examSubmissions.examId, examId)
        )
      )
      .limit(1);
    return row;
  },

  async findQuestionsAndOptionsByExamId(examId: string): Promise<{
    questions: ExamQuestionRow[];
    optionsByQ: Map<string, ExamOptionRow[]>;
  }> {
    const questions = await db
      .select()
      .from(examQuestions)
      .where(eq(examQuestions.examId, examId))
      .orderBy(asc(examQuestions.sortOrder));

    const qIds = questions.map((q) => q.id);
    const optRows = qIds.length
      ? await db
          .select()
          .from(examQuestionOptions)
          .where(inArray(examQuestionOptions.questionId, qIds))
          .orderBy(asc(examQuestionOptions.sortOrder))
      : [];

    const optionsByQ = new Map<string, ExamOptionRow[]>();
    for (const o of optRows) {
      const arr = optionsByQ.get(o.questionId) || [];
      arr.push(o);
      optionsByQ.set(o.questionId, arr);
    }

    return { questions, optionsByQ };
  },

  async createExamSubmission(params: {
    submissionId: string;
    applicationId: string;
    examId: string;
    examTitle: string;
    totalScore: number;
    maxScore: number;
    needsManualReview: boolean;
    warningsCount: number;
    autoSubmittedByWarnings: boolean;
    gradedAnswers: Array<{
      questionId: string;
      textAnswer: string | null;
      pointsAwarded: number;
      optionIds: Array<{ optionId: string | null; optionIndex: number }>;
    }>;
  }): Promise<void> {
    await db.transaction(async (tx) => {
      await tx.insert(examSubmissions).values({
        id: params.submissionId,
        applicationId: params.applicationId,
        examId: params.examId,
        examTitle: params.examTitle,
        totalScore: params.totalScore,
        maxScore: params.maxScore,
        needsManualReview: params.needsManualReview,
        warningsCount: params.warningsCount,
        autoSubmittedByWarnings: params.autoSubmittedByWarnings,
        gradedAt: params.needsManualReview ? null : new Date(),
      });

      for (const ga of params.gradedAnswers) {
        const subAnsId = crypto.randomUUID();
        await tx.insert(examSubmissionAnswers).values({
          id: subAnsId,
          submissionId: params.submissionId,
          questionId: ga.questionId,
          textAnswer: ga.textAnswer,
          pointsAwarded: ga.pointsAwarded,
        });

        if (ga.optionIds.length) {
          await tx.insert(examSubmissionSelectedOptions).values(
            ga.optionIds.map((item) => ({
              id: crypto.randomUUID(),
              submissionAnswerId: subAnsId,
              optionId: item.optionId,
              optionIndex: item.optionIndex,
            }))
          );
        }
      }
    });
  },

  async findSubmissionById(submissionId: string) {
    const [row] = await db
      .select()
      .from(examSubmissions)
      .where(eq(examSubmissions.id, submissionId))
      .limit(1);
    return row;
  },

  async applyManualGrading(params: {
    submissionId: string;
    examId: string;
    scores: Record<string, number>;
  }): Promise<{ totalScore: number; updatedAnswers: ExamSubmission['answers'] }> {
    const qRows = await db
      .select()
      .from(examQuestions)
      .where(eq(examQuestions.examId, params.examId));
    const maxPointsMap = new Map(qRows.map((q) => [q.id, q.points]));

    const ansRows = await db
      .select()
      .from(examSubmissionAnswers)
      .where(eq(examSubmissionAnswers.submissionId, params.submissionId));

    let totalScore = 0;
    const updatedAnswers: ExamSubmission['answers'] = [];

    await db.transaction(async (tx) => {
      for (const ans of ansRows) {
        const maxPts = maxPointsMap.get(ans.questionId) ?? 0;
        const proposed = params.scores[ans.questionId];
        const nextPoints =
          typeof proposed === 'number' && Number.isFinite(proposed)
            ? Math.max(0, Math.min(maxPts, Math.round(proposed)))
            : ans.pointsAwarded;

        totalScore += nextPoints;

        await tx
          .update(examSubmissionAnswers)
          .set({ pointsAwarded: nextPoints })
          .where(eq(examSubmissionAnswers.id, ans.id));

        const selOpts = await tx
          .select({ optionIndex: examSubmissionSelectedOptions.optionIndex })
          .from(examSubmissionSelectedOptions)
          .where(eq(examSubmissionSelectedOptions.submissionAnswerId, ans.id));

        updatedAnswers.push({
          questionId: ans.questionId,
          ...(selOpts.length
            ? { selectedOptionIndexes: selOpts.map((s) => s.optionIndex).sort((a, b) => a - b) }
            : {}),
          ...(ans.textAnswer !== null && ans.textAnswer !== undefined
            ? { textAnswer: ans.textAnswer }
            : {}),
          pointsAwarded: nextPoints,
        });
      }

      await tx
        .update(examSubmissions)
        .set({
          totalScore,
          needsManualReview: false,
          gradedAt: new Date(),
        })
        .where(eq(examSubmissions.id, params.submissionId));
    });

    return { totalScore, updatedAnswers };
  },
};

export function mapTemplateRow(row: VacancyTemplateRow): VacancyTemplate {
  return {
    id: row.id,
    name: row.name,
    title: row.title,
    companyName: row.companyName || undefined,
    area: row.area,
    location: row.location,
    workType: (row.workType as VacancyTemplate['workType']) || 'Híbrido',
    contractType: (row.contractType as VacancyTemplate['contractType']) || 'Tiempo Completo',
    description: row.description,
    requirements: row.requirements || [],
    selectionProcess: row.selectionProcess || [
      'Postulación en plataforma',
      'Revisión de CV y Récord de Notas',
    ],
    aboutCompany: row.aboutCompany || undefined,
    aboutCompanyImage: row.aboutCompanyImage || undefined,
    benefits: row.benefits || [],
    measurementRequirements: row.measurementRequirements || [],
    requiredDocuments: row.requiredDocuments || [],
    createdAt: row.createdAt.toISOString(),
  };
}
