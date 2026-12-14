import crypto from 'node:crypto';
import {
  camelize,
  camelizeAll,
  execute,
  insertRow,
  insertRows,
  query,
  queryOne,
  updateById,
  withTransaction,
  type Tx,
} from '../db/index.ts';
import type {
  ApplicationDocumentRow,
  ApplicationRow,
  CandidateProfileRow,
  ExamOptionRow,
  ExamQuestionRow,
  ExamSubmissionRow,
  InsertOf,
  MeasurementRequirementRow,
  VacancyExamRow,
  VacancyRow,
  VacancyTemplateRow,
} from '../db/types.ts';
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

export type DbTx = Tx;
export type {
  VacancyRow,
  VacancyTemplateRow,
  ApplicationRow,
  ExamQuestionRow,
  ExamOptionRow,
};

type VacancyInsert = InsertOf<
  VacancyRow,
  | 'id'
  | 'title'
  | 'area'
  | 'location'
  | 'workType'
  | 'contractType'
  | 'description'
  | 'aboutCompany'
  | 'companyName'
>;
type TemplateInsert = InsertOf<
  VacancyTemplateRow,
  'id' | 'name' | 'title' | 'area' | 'location' | 'workType' | 'contractType' | 'description'
>;
type ApplicationInsert = InsertOf<
  ApplicationRow,
  'id' | 'vacancyId' | 'candidateId' | 'candidateProfileSnapshot'
>;
type ApplicationDocumentInsert = InsertOf<
  ApplicationDocumentRow,
  'id' | 'applicationId' | 'documentId' | 'documentName' | 'fileName' | 'fileSize' | 'fileUrl'
>;

/** Lista de ids para usar como: WHERE x IN (SELECT value FROM OPENJSON(@ids)) */
const IN_IDS = '(SELECT value FROM OPENJSON(@ids))';

async function selectByIds<T>(
  table: string,
  column: string,
  ids: string[],
  orderBy = '',
  tx?: Tx
): Promise<T[]> {
  if (!ids.length) return [];
  const rows = await query(
    `SELECT * FROM dbo.[${table}] WHERE [${column}] IN ${IN_IDS}${orderBy ? ` ORDER BY ${orderBy}` : ''}`,
    { ids },
    tx
  );
  return camelizeAll<T>(rows, table);
}

/**
 * Borra exámenes y todo lo que depende de ellos. Las entregas (exam_submissions)
 * se borran primero porque SQL Server no permite la cascada doble que tenía PostgreSQL.
 */
async function deleteExamsByIds(tx: Tx, examIds: string[]) {
  if (!examIds.length) return;
  await execute(`DELETE FROM dbo.exam_submissions WHERE exam_id IN ${IN_IDS}`, { ids: examIds }, tx);
  await execute(
    `UPDATE dbo.exam_submission_selected_options SET option_id = NULL
     WHERE option_id IN (SELECT o.id FROM dbo.exam_question_options o
                         JOIN dbo.exam_questions q ON q.id = o.question_id
                         WHERE q.exam_id IN ${IN_IDS})`,
    { ids: examIds },
    tx
  );
  await execute(
    `DELETE FROM dbo.exam_submission_answers
     WHERE question_id IN (SELECT id FROM dbo.exam_questions WHERE exam_id IN ${IN_IDS})`,
    { ids: examIds },
    tx
  );
  await execute(`DELETE FROM dbo.vacancy_exams WHERE id IN ${IN_IDS}`, { ids: examIds }, tx);
}

/** Borra preguntas y lo que depende de ellas (respuestas y opciones elegidas). */
async function deleteQuestionsByIds(tx: Tx, questionIds: string[]) {
  if (!questionIds.length) return;
  await execute(
    `UPDATE dbo.exam_submission_selected_options SET option_id = NULL
     WHERE option_id IN (SELECT id FROM dbo.exam_question_options WHERE question_id IN ${IN_IDS})`,
    { ids: questionIds },
    tx
  );
  await execute(
    `DELETE FROM dbo.exam_submission_answers WHERE question_id IN ${IN_IDS}`,
    { ids: questionIds },
    tx
  );
  await execute(`DELETE FROM dbo.exam_questions WHERE id IN ${IN_IDS}`, { ids: questionIds }, tx);
}

export const recruitmentRepository = {
  // ---------- Vacancies ----------

  async findVacancyRows(onlyActive: boolean): Promise<VacancyRow[]> {
    const rows = await query(
      `SELECT * FROM dbo.vacancies${onlyActive ? " WHERE status = N'activa'" : ''} ORDER BY created_at DESC`
    );
    return camelizeAll<VacancyRow>(rows);
  },

  async findVacancyRowById(id: string): Promise<VacancyRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.vacancies WHERE id = @id', { id });
    return row ? camelize<VacancyRow>(row) : undefined;
  },

  async hydrateExamsForVacancies(
    vacancyIds: string[],
    includeCorrectAnswers: boolean
  ): Promise<Map<string, VacancyExam[]>> {
    const map = new Map<string, VacancyExam[]>();
    if (!vacancyIds.length) return map;

    const examRows = await selectByIds<VacancyExamRow>(
      'vacancy_exams',
      'vacancy_id',
      vacancyIds,
      'sort_order ASC, created_at ASC'
    );
    if (!examRows.length) return map;

    const qRows = await selectByIds<ExamQuestionRow>(
      'exam_questions',
      'exam_id',
      examRows.map((e) => e.id),
      'sort_order ASC'
    );
    const optRows = await selectByIds<ExamOptionRow>(
      'exam_question_options',
      'question_id',
      qRows.map((q) => q.id),
      'sort_order ASC'
    );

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

  async hydrateVacancies(rows: VacancyRow[], includeCorrectAnswers: boolean): Promise<Vacancy[]> {
    if (!rows.length) return [];
    const ids = rows.map((r) => r.id);

    type Child = { vacancyId: string; text: string; name: string; id: string; isMandatory: boolean };
    const [reqRows, benRows, stageRows, docRows, measRows, examsMap] = await Promise.all([
      selectByIds<Child>('vacancy_requirements', 'vacancy_id', ids, 'sort_order ASC'),
      selectByIds<Child>('vacancy_benefits', 'vacancy_id', ids, 'sort_order ASC'),
      selectByIds<Child>('vacancy_stages', 'vacancy_id', ids, 'sort_order ASC'),
      selectByIds<Child>('vacancy_required_documents', 'vacancy_id', ids, 'sort_order ASC'),
      selectByIds<MeasurementRequirementRow>(
        'measurement_requirements',
        'vacancy_id',
        ids,
        'sort_order ASC'
      ),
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
   * Sincroniza los exámenes de una convocatoria SIN borrar los ya existentes:
   *  - exámenes/preguntas que siguen existiendo -> se actualizan (se conservan las respuestas)
   *  - nuevos -> se insertan
   *  - los que RR. HH. quitó -> se eliminan (solo esos)
   */
  async replaceVacancyExamsInTx(tx: DbTx, vacancyId: string, exams: VacancyExam[]) {
    const VALID_TYPES = ['single_choice', 'multiple_choice', 'open_text'];
    const existingExams = await query<{ id: string }>(
      'SELECT id FROM dbo.vacancy_exams WHERE vacancy_id = @vacancyId',
      { vacancyId },
      tx
    );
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
        await updateById('vacancy_exams', examId, examValues, tx);
      } else {
        // Si el id enviado ya pertenece a OTRA convocatoria (o se repite), se genera uno nuevo.
        let candidateId = requestedId || crypto.randomUUID();
        if (requestedId) {
          const clash = await queryOne(
            'SELECT TOP 1 id FROM dbo.vacancy_exams WHERE id = @id',
            { id: requestedId },
            tx
          );
          if (clash) candidateId = crypto.randomUUID();
        }
        examId = candidateId;
        await insertRow('vacancy_exams', { id: examId, vacancyId, ...examValues }, tx);
      }
      keptExamIds.add(examId);

      const existingQuestions = isExisting
        ? await query<{ id: string }>(
            'SELECT id FROM dbo.exam_questions WHERE exam_id = @examId',
            { examId },
            tx
          )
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
        if (qRequestedId && existingQIds.has(qRequestedId) && !keptQIds.has(qRequestedId)) {
          questionId = qRequestedId;
          await updateById('exam_questions', questionId, qValues, tx);
          // Las opciones se recrean; las respuestas guardan el índice elegido (option_index).
          await execute(
            `UPDATE dbo.exam_submission_selected_options SET option_id = NULL
             WHERE option_id IN (SELECT id FROM dbo.exam_question_options WHERE question_id = @questionId)`,
            { questionId },
            tx
          );
          await execute(
            'DELETE FROM dbo.exam_question_options WHERE question_id = @questionId',
            { questionId },
            tx
          );
        } else {
          let newId = qRequestedId || crypto.randomUUID();
          if (qRequestedId) {
            const clash = await queryOne(
              'SELECT TOP 1 id FROM dbo.exam_questions WHERE id = @id',
              { id: qRequestedId },
              tx
            );
            if (clash) newId = crypto.randomUUID();
          }
          questionId = newId;
          await insertRow('exam_questions', { id: questionId, examId, ...qValues }, tx);
        }
        keptQIds.add(questionId);

        const options = Array.isArray(q.options) ? q.options : [];
        const correctSet = new Set(
          Array.isArray(q.correctOptionIndexes) ? q.correctOptionIndexes : []
        );
        if (options.length > 0 && qType !== 'open_text') {
          await insertRows(
            'exam_question_options',
            options.map((label, optIdx) => ({
              id: crypto.randomUUID(),
              questionId,
              label: (String(label ?? '').trim() || `Opción ${optIdx + 1}`).slice(0, 1000),
              isCorrect: correctSet.has(optIdx),
              sortOrder: optIdx,
            })),
            tx
          );
        }
      }

      // Eliminar solo las preguntas que RR. HH. quitó de este examen.
      await deleteQuestionsByIds(
        tx,
        [...existingQIds].filter((id) => !keptQIds.has(id))
      );
    }

    // Eliminar solo los exámenes que RR. HH. quitó de la convocatoria.
    await deleteExamsByIds(
      tx,
      [...existingExamIds].filter((id) => !keptExamIds.has(id))
    );
  },

  async replaceVacancyChildrenInTx(
    tx: DbTx,
    vacancyId: string,
    payload: Partial<Vacancy>,
    stagesToSave?: string[]
  ) {
    if (Array.isArray(payload.requirements)) {
      await execute('DELETE FROM dbo.vacancy_requirements WHERE vacancy_id = @vacancyId', { vacancyId }, tx);
      const cleaned = payload.requirements.map((t) => t.trim()).filter(Boolean);
      await insertRows(
        'vacancy_requirements',
        cleaned.map((text, idx) => ({ id: crypto.randomUUID(), vacancyId, text, sortOrder: idx })),
        tx
      );
    }

    if (Array.isArray(payload.benefits)) {
      await execute('DELETE FROM dbo.vacancy_benefits WHERE vacancy_id = @vacancyId', { vacancyId }, tx);
      const cleaned = payload.benefits.map((t) => t.trim()).filter(Boolean);
      await insertRows(
        'vacancy_benefits',
        cleaned.map((text, idx) => ({ id: crypto.randomUUID(), vacancyId, text, sortOrder: idx })),
        tx
      );
    }

    if (stagesToSave) {
      await execute('DELETE FROM dbo.vacancy_stages WHERE vacancy_id = @vacancyId', { vacancyId }, tx);
      await insertRows(
        'vacancy_stages',
        stagesToSave.map((name, idx) => ({
          id: crypto.randomUUID(),
          vacancyId,
          name,
          sortOrder: idx,
          isBaseStage: idx < 2,
        })),
        tx
      );
    }

    if (Array.isArray(payload.requiredDocuments)) {
      await execute(
        'DELETE FROM dbo.vacancy_required_documents WHERE vacancy_id = @vacancyId',
        { vacancyId },
        tx
      );
      const cleanedDocs = payload.requiredDocuments.filter((d) => d.name?.trim());
      await insertRows(
        'vacancy_required_documents',
        cleanedDocs.map((d, idx) => ({
          id: d.id?.trim() || crypto.randomUUID(),
          vacancyId,
          name: d.name.trim(),
          isMandatory: Boolean(d.isMandatory),
          sortOrder: idx,
        })),
        tx
      );
    }

    if (Array.isArray(payload.measurementRequirements)) {
      await execute(
        'DELETE FROM dbo.measurement_requirements WHERE vacancy_id = @vacancyId',
        { vacancyId },
        tx
      );
      const cleanedMeas = payload.measurementRequirements.filter((m) => m.skillName?.trim());
      await insertRows(
        'measurement_requirements',
        cleanedMeas.map((m, idx) => ({
          id: m.id?.trim() || crypto.randomUUID(),
          vacancyId,
          skillName: m.skillName.trim(),
          category: m.category || 'tecnica',
          description: m.description?.trim() || null,
          minScoreExpected: Math.max(0, Math.min(5, Number(m.minScoreExpected ?? 3))),
          isMandatory: Boolean(m.isMandatory),
          sortOrder: idx,
        })),
        tx
      );
    }

    if (Array.isArray(payload.exams)) {
      await this.replaceVacancyExamsInTx(tx, vacancyId, payload.exams);
    }
  },

  async insertVacancyWithChildren(
    vacancyValues: VacancyInsert,
    children: Partial<Vacancy>,
    stagesToSave: string[]
  ): Promise<void> {
    await withTransaction(async (tx) => {
      await insertRow('vacancies', { ...vacancyValues }, tx);
      await this.replaceVacancyChildrenInTx(tx, vacancyValues.id, children, stagesToSave);
    });
  },

  async updateVacancyWithChildren(params: {
    id: string;
    buildUpdates: (existing: VacancyRow) => Partial<VacancyRow>;
    children: Partial<Vacancy>;
    resolveStages?: (payloadStages: string[] | undefined) => string[] | undefined;
  }): Promise<boolean> {
    return withTransaction(async (tx) => {
      const existingRow = await queryOne(
        'SELECT TOP 1 * FROM dbo.vacancies WITH (UPDLOCK) WHERE id = @id',
        { id: params.id },
        tx
      );
      if (!existingRow) return false;
      const existing = camelize<VacancyRow>(existingRow);

      await updateById('vacancies', params.id, { ...params.buildUpdates(existing) }, tx);

      const stagesToSave = params.resolveStages
        ? params.resolveStages(params.children.selectionProcess)
        : undefined;
      await this.replaceVacancyChildrenInTx(tx, params.id, params.children, stagesToSave);
      return true;
    });
  },

  async deleteVacancyById(id: string): Promise<boolean> {
    return withTransaction(async (tx) => {
      const exams = await query<{ id: string }>(
        'SELECT id FROM dbo.vacancy_exams WHERE vacancy_id = @id',
        { id },
        tx
      );
      await deleteExamsByIds(tx, exams.map((e) => e.id));
      const deleted = await execute('DELETE FROM dbo.vacancies WHERE id = @id', { id }, tx);
      return deleted > 0;
    });
  },

  async countVacancyStages(vacancyId: string): Promise<number> {
    const row = await queryOne<{ total: number }>(
      'SELECT COUNT(*) AS total FROM dbo.vacancy_stages WHERE vacancy_id = @vacancyId',
      { vacancyId }
    );
    return Number(row?.total || 0);
  },

  async findMeasurementRequirements(vacancyId: string): Promise<MeasurementRequirementRow[]> {
    const rows = await query(
      'SELECT * FROM dbo.measurement_requirements WHERE vacancy_id = @vacancyId',
      { vacancyId }
    );
    return camelizeAll<MeasurementRequirementRow>(rows);
  },

  // ---------- Templates ----------

  async findAllTemplateRows(): Promise<VacancyTemplateRow[]> {
    const rows = await query('SELECT * FROM dbo.vacancy_templates ORDER BY created_at DESC');
    return camelizeAll<VacancyTemplateRow>(rows, 'vacancy_templates');
  },

  async findTemplateRowById(id: string): Promise<VacancyTemplateRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.vacancy_templates WHERE id = @id', { id });
    return row ? camelize<VacancyTemplateRow>(row, 'vacancy_templates') : undefined;
  },

  async insertTemplate(values: TemplateInsert): Promise<VacancyTemplateRow> {
    return insertRow<VacancyTemplateRow>('vacancy_templates', { ...values });
  },

  async updateTemplateById(
    id: string,
    values: Partial<VacancyTemplateRow>
  ): Promise<VacancyTemplateRow> {
    return (await updateById<VacancyTemplateRow>('vacancy_templates', id, { ...values }))!;
  },

  async deleteTemplateById(id: string): Promise<boolean> {
    const deleted = await execute('DELETE FROM dbo.vacancy_templates WHERE id = @id', { id });
    return deleted > 0;
  },

  // ---------- Applications ----------

  async hydrateApplications(appRows: ApplicationRow[]): Promise<JobApplication[]> {
    if (!appRows.length) return [];
    const appIds = appRows.map((a) => a.id);

    type MeasAnswer = { applicationId: string; requirementId: string; skillName: string; score: number };
    type DocLite = Omit<ApplicationDocumentRow, 'fileUrl' | 'reviewedByUserId' | 'updatedAt'> & {
      isEmbedded: boolean | number;
    };

    const [measRows, docRows, subRows] = await Promise.all([
      selectByIds<MeasAnswer>('application_measurement_answers', 'application_id', appIds),
      // RENDIMIENTO: no se trae el contenido del archivo (file_url puede pesar varios MB
      // en base64). Solo se calcula si es un archivo embebido o un marcador.
      query<DocLite>(
        `SELECT id,
                application_id      AS applicationId,
                document_id         AS documentId,
                document_name       AS documentName,
                file_name           AS fileName,
                file_size           AS fileSize,
                CAST(CASE WHEN LEFT(file_url, 5) = 'data:' THEN 1 ELSE 0 END AS BIT) AS isEmbedded,
                storage_provider    AS storageProvider,
                status,
                comentario_rechazo  AS comentarioRechazo,
                resubmitted_at      AS resubmittedAt
         FROM dbo.application_documents
         WHERE application_id IN ${IN_IDS}`,
        { ids: appIds }
      ),
      selectByIds<ExamSubmissionRow>(
        'exam_submissions',
        'application_id',
        appIds,
        'submitted_at ASC'
      ),
    ]);

    type SubAnswer = {
      id: string;
      submissionId: string;
      questionId: string;
      textAnswer: string | null;
      pointsAwarded: number;
    };
    const subAnsRows = await selectByIds<SubAnswer>(
      'exam_submission_answers',
      'submission_id',
      subRows.map((s) => s.id)
    );
    const selOptRows = await selectByIds<{ submissionAnswerId: string; optionIndex: number }>(
      'exam_submission_selected_options',
      'submission_answer_id',
      subAnsRows.map((a) => a.id)
    );

    const selByAns = new Map<string, number[]>();
    for (const s of selOptRows) {
      const arr = selByAns.get(s.submissionAnswerId) || [];
      arr.push(s.optionIndex);
      selByAns.set(s.submissionAnswerId, arr);
    }

    const ansBySub = new Map<string, SubAnswer[]>();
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

    const measByApp = new Map<string, MeasAnswer[]>();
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
      const snapshot = (a.candidateProfileSnapshot || {}) as unknown as CandidateProfile;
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
    const conditions: string[] = [];
    const sqlParams: Record<string, unknown> = {};
    if (!params.staff) {
      conditions.push('candidate_id = @userId');
      sqlParams.userId = params.userId;
    }
    if (params.vacancyId) {
      conditions.push('vacancy_id = @vacancyId');
      sqlParams.vacancyId = params.vacancyId;
    }

    let text = `SELECT * FROM dbo.job_applications${
      conditions.length ? ` WHERE ${conditions.join(' AND ')}` : ''
    } ORDER BY submitted_at DESC`;

    if (params.limit !== undefined || params.offset !== undefined) {
      sqlParams.offset = Math.max(0, Math.trunc(params.offset ?? 0));
      text += ' OFFSET @offset ROWS';
      if (params.limit !== undefined) {
        sqlParams.limit = Math.max(0, Math.trunc(params.limit));
        text += ' FETCH NEXT @limit ROWS ONLY';
      }
    }

    const rows = await query(text, sqlParams);
    return camelizeAll<ApplicationRow>(rows, 'job_applications');
  },

  async findApplicationById(id: string): Promise<ApplicationRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.job_applications WHERE id = @id', { id });
    return row ? camelize<ApplicationRow>(row, 'job_applications') : undefined;
  },

  async findApplicationByVacancyAndCandidate(
    vacancyId: string,
    candidateId: string
  ): Promise<{ id: string; status: string } | undefined> {
    return queryOne(
      `SELECT TOP 1 id, status FROM dbo.job_applications
       WHERE vacancy_id = @vacancyId AND candidate_id = @candidateId`,
      { vacancyId, candidateId }
    );
  },

  async createApplicationTransaction(params: {
    userId: string;
    profileUpdate: Partial<CandidateProfileRow>;
    applicationInsert: ApplicationInsert;
    measurementAnswers: Array<{ requirementId: string; skillName: string; score: number }>;
    documents: UploadedDocument[];
  }): Promise<ApplicationRow> {
    return withTransaction(async (tx) => {
      const profile = await queryOne<{ id: string }>(
        'SELECT TOP 1 id FROM dbo.candidate_profiles WHERE user_id = @userId',
        { userId: params.userId },
        tx
      );
      if (profile) {
        await updateById('candidate_profiles', profile.id, { ...params.profileUpdate }, tx);
      }

      const inserted = await insertRow<ApplicationRow>(
        'job_applications',
        { ...params.applicationInsert },
        tx
      );

      await insertRows(
        'application_measurement_answers',
        params.measurementAnswers.map((a) => ({
          id: crypto.randomUUID(),
          applicationId: params.applicationInsert.id,
          requirementId: a.requirementId,
          skillName: a.skillName,
          score: Math.max(0, Math.min(5, Number(a.score || 0))),
        })),
        tx
      );

      await insertRows(
        'application_documents',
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
        })),
        tx
      );

      return inserted;
    });
  },

  async updateApplication(id: string, values: Partial<ApplicationRow>): Promise<ApplicationRow> {
    return (await updateById<ApplicationRow>('job_applications', id, { ...values }))!;
  },

  async deleteApplicationById(id: string): Promise<void> {
    await execute('DELETE FROM dbo.job_applications WHERE id = @id', { id });
  },

  // ---------- Documents ----------

  async findRequiredDocuments(
    vacancyId: string
  ): Promise<Array<{ id: string; name: string; isMandatory: boolean }>> {
    return query(
      `SELECT id, name, is_mandatory AS isMandatory
       FROM dbo.vacancy_required_documents WHERE vacancy_id = @vacancyId`,
      { vacancyId }
    );
  },

  async findApplicationDocument(
    applicationId: string,
    documentId: string
  ): Promise<ApplicationDocumentRow | undefined> {
    const row = await queryOne(
      `SELECT TOP 1 * FROM dbo.application_documents
       WHERE application_id = @applicationId AND document_id = @documentId`,
      { applicationId, documentId }
    );
    return row ? camelize<ApplicationDocumentRow>(row) : undefined;
  },

  async updateApplicationDocumentById(
    id: string,
    values: Partial<ApplicationDocumentRow>
  ): Promise<void> {
    await updateById('application_documents', id, { ...values });
  },

  async insertApplicationDocument(values: ApplicationDocumentInsert): Promise<void> {
    await insertRows('application_documents', [{ ...values }]);
  },

  // ---------- Exams & Submissions ----------

  async replaceVacancyExams(
    vacancyId: string,
    exams: VacancyExam[],
    examAccessMode?: Vacancy['examAccessMode']
  ): Promise<boolean> {
    return withTransaction(async (tx) => {
      const vac = await queryOne(
        'SELECT TOP 1 id FROM dbo.vacancies WITH (UPDLOCK) WHERE id = @vacancyId',
        { vacancyId },
        tx
      );
      if (!vac) return false;

      if (examAccessMode === 'all_first_stage' || examAccessMode === 'admin_enabled_only') {
        await updateById('vacancies', vacancyId, { examAccessMode, updatedAt: new Date() }, tx);
      }

      await this.replaceVacancyExamsInTx(tx, vacancyId, exams);
      return true;
    });
  },

  async findExamInVacancy(examId: string, vacancyId: string): Promise<VacancyExamRow | undefined> {
    const row = await queryOne(
      'SELECT TOP 1 * FROM dbo.vacancy_exams WHERE id = @examId AND vacancy_id = @vacancyId',
      { examId, vacancyId }
    );
    return row ? camelize<VacancyExamRow>(row) : undefined;
  },

  async findSubmissionByApplicationAndExam(
    applicationId: string,
    examId: string
  ): Promise<{ id: string } | undefined> {
    return queryOne(
      `SELECT TOP 1 id FROM dbo.exam_submissions
       WHERE application_id = @applicationId AND exam_id = @examId`,
      { applicationId, examId }
    );
  },

  async findQuestionsAndOptionsByExamId(examId: string): Promise<{
    questions: ExamQuestionRow[];
    optionsByQ: Map<string, ExamOptionRow[]>;
  }> {
    const questions = camelizeAll<ExamQuestionRow>(
      await query('SELECT * FROM dbo.exam_questions WHERE exam_id = @examId ORDER BY sort_order ASC', {
        examId,
      })
    );

    const optRows = await selectByIds<ExamOptionRow>(
      'exam_question_options',
      'question_id',
      questions.map((q) => q.id),
      'sort_order ASC'
    );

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
    await withTransaction(async (tx) => {
      await insertRows(
        'exam_submissions',
        [
          {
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
          },
        ],
        tx
      );

      for (const ga of params.gradedAnswers) {
        const subAnsId = crypto.randomUUID();
        await insertRows(
          'exam_submission_answers',
          [
            {
              id: subAnsId,
              submissionId: params.submissionId,
              questionId: ga.questionId,
              textAnswer: ga.textAnswer,
              pointsAwarded: ga.pointsAwarded,
            },
          ],
          tx
        );

        await insertRows(
          'exam_submission_selected_options',
          ga.optionIds.map((item) => ({
            id: crypto.randomUUID(),
            submissionAnswerId: subAnsId,
            optionId: item.optionId,
            optionIndex: item.optionIndex,
          })),
          tx
        );
      }
    });
  },

  async findSubmissionById(submissionId: string): Promise<ExamSubmissionRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.exam_submissions WHERE id = @submissionId', {
      submissionId,
    });
    return row ? camelize<ExamSubmissionRow>(row) : undefined;
  },

  async applyManualGrading(params: {
    submissionId: string;
    examId: string;
    scores: Record<string, number>;
  }): Promise<{ totalScore: number; updatedAnswers: ExamSubmission['answers'] }> {
    const qRows = await query<{ id: string; points: number }>(
      'SELECT id, points FROM dbo.exam_questions WHERE exam_id = @examId',
      { examId: params.examId }
    );
    const maxPointsMap = new Map(qRows.map((q) => [q.id, q.points]));

    const ansRows = await query<{
      id: string;
      questionId: string;
      textAnswer: string | null;
      pointsAwarded: number;
    }>(
      `SELECT id, question_id AS questionId, text_answer AS textAnswer, points_awarded AS pointsAwarded
       FROM dbo.exam_submission_answers WHERE submission_id = @submissionId`,
      { submissionId: params.submissionId }
    );

    let totalScore = 0;
    const updatedAnswers: ExamSubmission['answers'] = [];

    await withTransaction(async (tx) => {
      for (const ans of ansRows) {
        const maxPts = maxPointsMap.get(ans.questionId) ?? 0;
        const proposed = params.scores[ans.questionId];
        const nextPoints =
          typeof proposed === 'number' && Number.isFinite(proposed)
            ? Math.max(0, Math.min(maxPts, Math.round(proposed)))
            : ans.pointsAwarded;

        totalScore += nextPoints;

        await execute(
          'UPDATE dbo.exam_submission_answers SET points_awarded = @points WHERE id = @id',
          { points: nextPoints, id: ans.id },
          tx
        );

        const selOpts = await query<{ optionIndex: number }>(
          `SELECT option_index AS optionIndex FROM dbo.exam_submission_selected_options
           WHERE submission_answer_id = @id`,
          { id: ans.id },
          tx
        );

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

      await updateById(
        'exam_submissions',
        params.submissionId,
        { totalScore, needsManualReview: false, gradedAt: new Date() },
        tx
      );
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
