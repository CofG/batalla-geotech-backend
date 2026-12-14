import {
  pgTable,
  text,
  integer,
  boolean,
  timestamp,
  jsonb,
  uniqueIndex,
  index,
} from 'drizzle-orm/pg-core';

export const users = pgTable(
  'users',
  {
    id: text('id').primaryKey(),
    uid: text('uid').unique(),
    email: text('email').notNull().unique(),
    passwordHash: text('password_hash'),
    fullName: text('full_name').notNull(),
    role: text('role').notNull().default('candidate'), // 'candidate' | 'company' | 'admin'
    status: text('status').notNull().default('active'), // 'active' | 'inactive'
    authProvider: text('auth_provider').notNull().default('local'), // 'local' | 'google'
    avatarUrl: text('avatar_url'),
    emailVerifiedAt: timestamp('email_verified_at', { withTimezone: true }),
    tokenVersion: integer('token_version').notNull().default(0),
    createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
    updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    index('idx_users_role').on(table.role),
    index('idx_users_status').on(table.status),
  ]
);

// Registro de auditoría: quién hizo qué acción sensible y cuándo.
export const auditLogs = pgTable(
  'audit_logs',
  {
    id: text('id').primaryKey(),
    actorUserId: text('actor_user_id').references(() => users.id, { onDelete: 'set null' }),
    actorEmail: text('actor_email'),
    action: text('action').notNull(),
    entityType: text('entity_type').notNull(),
    entityId: text('entity_id'),
    details: jsonb('details').$type<Record<string, unknown>>(),
    ipAddress: text('ip_address'),
    createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    index('idx_audit_logs_actor').on(table.actorUserId),
    index('idx_audit_logs_entity').on(table.entityType, table.entityId),
    index('idx_audit_logs_created').on(table.createdAt),
  ]
);

export const passwordResetTokens = pgTable(
  'password_reset_tokens',
  {
    id: text('id').primaryKey(),
    userId: text('user_id')
      .notNull()
      .references(() => users.id, { onDelete: 'cascade' }),
    tokenHash: text('token_hash').notNull().unique(),
    expiresAt: timestamp('expires_at', { withTimezone: true }).notNull(),
    usedAt: timestamp('used_at', { withTimezone: true }),
    createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    index('idx_password_reset_user').on(table.userId),
    index('idx_password_reset_token_hash').on(table.tokenHash),
  ]
);

export const candidateProfiles = pgTable('candidate_profiles', {
  id: text('id').primaryKey(),
  userId: text('user_id')
    .notNull()
    .unique()
    .references(() => users.id, { onDelete: 'cascade' }),
  firstName: text('first_name').notNull().default(''),
  lastName: text('last_name').notNull().default(''),
  email: text('email').notNull(),
  phone: text('phone').notNull().default(''),
  gender: text('gender').notNull().default('Preferir no decir'),
  birthDate: text('birth_date').notNull().default(''),
  cityResidence: text('city_residence').notNull().default(''),
  disabilityDeclaration: text('disability_declaration').notNull().default('Sin discapacidad'),
  disabilityDetails: text('disability_details'),
  isComplete: boolean('is_complete').notNull().default(false),
  updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
});

export const vacancyTemplates = pgTable('vacancy_templates', {
  id: text('id').primaryKey(),
  name: text('name').notNull(),
  title: text('title').notNull(),
  companyName: text('company_name'),
  area: text('area').notNull(),
  location: text('location').notNull(),
  workType: text('work_type').notNull(),
  contractType: text('contract_type').notNull(),
  description: text('description').notNull(),
  requirements: jsonb('requirements').$type<string[]>().notNull().default([]),
  selectionProcess: jsonb('selection_process').$type<string[]>().notNull().default([]),
  aboutCompany: text('about_company'),
  aboutCompanyImage: text('about_company_image'),
  benefits: jsonb('benefits').$type<string[]>().notNull().default([]),
  measurementRequirements: jsonb('measurement_requirements')
    .$type<
      Array<{
        id: string;
        vacancyId: string;
        skillName: string;
        category: 'tecnica' | 'herramienta' | 'idioma' | 'blanda';
        description?: string;
        minScoreExpected: number;
        isMandatory: boolean;
      }>
    >()
    .notNull()
    .default([]),
  requiredDocuments: jsonb('required_documents')
    .$type<Array<{ id: string; name: string; isMandatory: boolean }>>()
    .notNull()
    .default([]),
  createdByUserId: text('created_by_user_id').references(() => users.id, { onDelete: 'set null' }),
  createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
  updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
});

export const vacancies = pgTable(
  'vacancies',
  {
    id: text('id').primaryKey(),
    title: text('title').notNull(),
    area: text('area').notNull(),
    location: text('location').notNull(),
    workType: text('work_type').notNull(), // 'Presencial' | 'Híbrido' | 'Remoto'
    contractType: text('contract_type').notNull(), // 'Tiempo Completo' | 'Medio Tiempo' | 'Proyecto'
    description: text('description').notNull(),
    aboutCompany: text('about_company').notNull(),
    aboutCompanyImage: text('about_company_image'),
    examAccessMode: text('exam_access_mode').notNull().default('all_first_stage'),
    status: text('status').notNull().default('activa'), // 'activa' | 'borrador' | 'cerrada'
    companyName: text('company_name').notNull(),
    companyLogo: text('company_logo'),
    createdByUserId: text('created_by_user_id').references(() => users.id, { onDelete: 'set null' }),
    createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
    updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [index('idx_vacancies_status').on(table.status)]
);

export const vacancyRequirements = pgTable(
  'vacancy_requirements',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    text: text('text').notNull(),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_vacancy_requirements_vacancy').on(table.vacancyId)]
);

export const vacancyBenefits = pgTable(
  'vacancy_benefits',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    text: text('text').notNull(),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_vacancy_benefits_vacancy').on(table.vacancyId)]
);

export const vacancyStages = pgTable(
  'vacancy_stages',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    name: text('name').notNull(),
    sortOrder: integer('sort_order').notNull().default(0),
    isBaseStage: boolean('is_base_stage').notNull().default(false),
  },
  (table) => [index('idx_vacancy_stages_vacancy').on(table.vacancyId)]
);

export const vacancyRequiredDocuments = pgTable(
  'vacancy_required_documents',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    name: text('name').notNull(),
    isMandatory: boolean('is_mandatory').notNull().default(true),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_vacancy_req_docs_vacancy').on(table.vacancyId)]
);

export const measurementRequirements = pgTable(
  'measurement_requirements',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    skillName: text('skill_name').notNull(),
    category: text('category').notNull(), // 'tecnica' | 'herramienta' | 'idioma' | 'blanda'
    description: text('description'),
    minScoreExpected: integer('min_score_expected').notNull().default(3),
    isMandatory: boolean('is_mandatory').notNull().default(true),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_measurement_reqs_vacancy').on(table.vacancyId)]
);

export const vacancyExams = pgTable(
  'vacancy_exams',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    title: text('title').notNull(),
    description: text('description'),
    isEnabled: boolean('is_enabled').notNull().default(true),
    sortOrder: integer('sort_order').notNull().default(0),
    createdAt: timestamp('created_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [index('idx_vacancy_exams_vacancy').on(table.vacancyId)]
);

export const examQuestions = pgTable(
  'exam_questions',
  {
    id: text('id').primaryKey(),
    examId: text('exam_id')
      .notNull()
      .references(() => vacancyExams.id, { onDelete: 'cascade' }),
    text: text('text').notNull(),
    type: text('type').notNull(), // 'single_choice' | 'multiple_choice' | 'open_text'
    points: integer('points').notNull().default(10),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_exam_questions_exam').on(table.examId)]
);

export const examQuestionOptions = pgTable(
  'exam_question_options',
  {
    id: text('id').primaryKey(),
    questionId: text('question_id')
      .notNull()
      .references(() => examQuestions.id, { onDelete: 'cascade' }),
    label: text('label').notNull(),
    isCorrect: boolean('is_correct').notNull().default(false),
    sortOrder: integer('sort_order').notNull().default(0),
  },
  (table) => [index('idx_exam_options_question').on(table.questionId)]
);

export const jobApplications = pgTable(
  'job_applications',
  {
    id: text('id').primaryKey(),
    vacancyId: text('vacancy_id')
      .notNull()
      .references(() => vacancies.id, { onDelete: 'cascade' }),
    candidateId: text('candidate_id')
      .notNull()
      .references(() => users.id, { onDelete: 'cascade' }),
    candidateProfileSnapshot: jsonb('candidate_profile_snapshot')
      .$type<Record<string, unknown>>()
      .notNull(),
    currentStageIndex: integer('current_stage_index').notNull().default(0),
    status: text('status').notNull().default('Postulado'),
    matchScorePercentage: integer('match_score_percentage').notNull().default(0),
    notes: text('notes'),
    submittedAt: timestamp('submitted_at', { withTimezone: true }).defaultNow().notNull(),
    updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    uniqueIndex('uq_application_vacancy_candidate').on(table.vacancyId, table.candidateId),
    index('idx_applications_vacancy').on(table.vacancyId),
    index('idx_applications_candidate').on(table.candidateId),
  ]
);

export const applicationMeasurementAnswers = pgTable(
  'application_measurement_answers',
  {
    id: text('id').primaryKey(),
    applicationId: text('application_id')
      .notNull()
      .references(() => jobApplications.id, { onDelete: 'cascade' }),
    requirementId: text('requirement_id').notNull(),
    skillName: text('skill_name').notNull(),
    score: integer('score').notNull().default(0),
  },
  (table) => [index('idx_app_measurement_answers_app').on(table.applicationId)]
);

export const applicationDocuments = pgTable(
  'application_documents',
  {
    id: text('id').primaryKey(),
    applicationId: text('application_id')
      .notNull()
      .references(() => jobApplications.id, { onDelete: 'cascade' }),
    documentId: text('document_id').notNull(),
    documentName: text('document_name').notNull(),
    fileName: text('file_name').notNull(),
    fileSize: text('file_size').notNull(),
    fileUrl: text('file_url').notNull(),
    storageProvider: text('storage_provider').notNull().default('local'),
    status: text('status').notNull().default('Pendiente de revisión'),
    comentarioRechazo: text('comentario_rechazo'),
    resubmittedAt: timestamp('resubmitted_at', { withTimezone: true }),
    reviewedByUserId: text('reviewed_by_user_id').references(() => users.id, {
      onDelete: 'set null',
    }),
    updatedAt: timestamp('updated_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    uniqueIndex('uq_app_doc_app_document').on(table.applicationId, table.documentId),
    index('idx_app_docs_app').on(table.applicationId),
  ]
);

export const examSubmissions = pgTable(
  'exam_submissions',
  {
    id: text('id').primaryKey(),
    applicationId: text('application_id')
      .notNull()
      .references(() => jobApplications.id, { onDelete: 'cascade' }),
    examId: text('exam_id')
      .notNull()
      .references(() => vacancyExams.id, { onDelete: 'cascade' }),
    examTitle: text('exam_title').notNull(),
    totalScore: integer('total_score').notNull().default(0),
    maxScore: integer('max_score').notNull().default(0),
    needsManualReview: boolean('needs_manual_review').notNull().default(false),
    warningsCount: integer('warnings_count').notNull().default(0),
    autoSubmittedByWarnings: boolean('auto_submitted_by_warnings').notNull().default(false),
    submittedAt: timestamp('submitted_at', { withTimezone: true }).defaultNow().notNull(),
    gradedAt: timestamp('graded_at', { withTimezone: true }),
  },
  (table) => [
    uniqueIndex('uq_exam_submission_app_exam').on(table.applicationId, table.examId),
    index('idx_exam_submissions_app').on(table.applicationId),
  ]
);

export const examSubmissionAnswers = pgTable(
  'exam_submission_answers',
  {
    id: text('id').primaryKey(),
    submissionId: text('submission_id')
      .notNull()
      .references(() => examSubmissions.id, { onDelete: 'cascade' }),
    questionId: text('question_id')
      .notNull()
      .references(() => examQuestions.id, { onDelete: 'cascade' }),
    textAnswer: text('text_answer'),
    pointsAwarded: integer('points_awarded').notNull().default(0),
  },
  (table) => [index('idx_exam_sub_answers_sub').on(table.submissionId)]
);

export const examSubmissionSelectedOptions = pgTable(
  'exam_submission_selected_options',
  {
    id: text('id').primaryKey(),
    submissionAnswerId: text('submission_answer_id')
      .notNull()
      .references(() => examSubmissionAnswers.id, { onDelete: 'cascade' }),
    optionId: text('option_id').references(() => examQuestionOptions.id, {
      onDelete: 'set null',
    }),
    optionIndex: integer('option_index').notNull(),
  },
  (table) => [index('idx_exam_sub_sel_opts_answer').on(table.submissionAnswerId)]
);
