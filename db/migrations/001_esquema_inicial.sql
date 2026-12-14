-- 001: Esquema inicial del sistema de reclutamiento (SQL Server / Azure SQL).
-- Idempotente: se puede ejecutar varias veces sin error ni pérdida de datos.
-- El backend lo ejecuta solo al iniciar (backend/db/migrate.ts).
--
-- Nota sobre borrados en cascada: SQL Server no permite dos caminos de cascada hacia
-- la misma tabla. Las relaciones marcadas "NO ACTION" se limpian desde el código
-- (repositories) antes de borrar, con el mismo resultado que tenía PostgreSQL.

IF OBJECT_ID(N'dbo.users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.users (
        id                 NVARCHAR(128)  NOT NULL CONSTRAINT PK_users PRIMARY KEY,
        uid                NVARCHAR(128)  NULL,
        email              NVARCHAR(320)  NOT NULL,
        password_hash      NVARCHAR(512)  NULL,
        full_name          NVARCHAR(300)  NOT NULL,
        role               NVARCHAR(32)   NOT NULL CONSTRAINT DF_users_role DEFAULT (N'candidate'),
        status             NVARCHAR(32)   NOT NULL CONSTRAINT DF_users_status DEFAULT (N'active'),
        auth_provider      NVARCHAR(32)   NOT NULL CONSTRAINT DF_users_auth_provider DEFAULT (N'local'),
        avatar_url         NVARCHAR(MAX)  NULL,
        email_verified_at  DATETIMEOFFSET(3) NULL,
        token_version      INT            NOT NULL CONSTRAINT DF_users_token_version DEFAULT (0),
        created_at         DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_users_created_at DEFAULT (SYSDATETIMEOFFSET()),
        updated_at         DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_users_updated_at DEFAULT (SYSDATETIMEOFFSET()),
        CONSTRAINT UQ_users_email UNIQUE (email)
    );
    -- uid es opcional (solo cuentas de Google): único solo cuando tiene valor.
    CREATE UNIQUE INDEX UX_users_uid ON dbo.users (uid) WHERE uid IS NOT NULL;
    CREATE INDEX IX_users_role ON dbo.users (role);
    CREATE INDEX IX_users_status ON dbo.users (status);
END;
GO

IF OBJECT_ID(N'dbo.audit_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.audit_logs (
        id             NVARCHAR(128) NOT NULL CONSTRAINT PK_audit_logs PRIMARY KEY,
        actor_user_id  NVARCHAR(128) NULL
            CONSTRAINT FK_audit_logs_users REFERENCES dbo.users (id) ON DELETE SET NULL,
        actor_email    NVARCHAR(320) NULL,
        action         NVARCHAR(100) NOT NULL,
        entity_type    NVARCHAR(64)  NOT NULL,
        entity_id      NVARCHAR(128) NULL,
        details        NVARCHAR(MAX) NULL,
        ip_address     NVARCHAR(64)  NULL,
        created_at     DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_audit_logs_created_at DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_audit_logs_actor ON dbo.audit_logs (actor_user_id);
    CREATE INDEX IX_audit_logs_entity ON dbo.audit_logs (entity_type, entity_id);
    CREATE INDEX IX_audit_logs_created ON dbo.audit_logs (created_at);
END;
GO

IF OBJECT_ID(N'dbo.password_reset_tokens', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.password_reset_tokens (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_password_reset_tokens PRIMARY KEY,
        user_id     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_password_reset_tokens_users REFERENCES dbo.users (id) ON DELETE CASCADE,
        token_hash  NVARCHAR(128) NOT NULL CONSTRAINT UQ_password_reset_tokens_hash UNIQUE,
        expires_at  DATETIMEOFFSET(3) NOT NULL,
        used_at     DATETIMEOFFSET(3) NULL,
        created_at  DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_password_reset_tokens_created_at DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_password_reset_user ON dbo.password_reset_tokens (user_id);
END;
GO

IF OBJECT_ID(N'dbo.candidate_profiles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.candidate_profiles (
        id                      NVARCHAR(128) NOT NULL CONSTRAINT PK_candidate_profiles PRIMARY KEY,
        user_id                 NVARCHAR(128) NOT NULL
            CONSTRAINT FK_candidate_profiles_users REFERENCES dbo.users (id) ON DELETE CASCADE
            CONSTRAINT UQ_candidate_profiles_user UNIQUE,
        first_name              NVARCHAR(200) NOT NULL CONSTRAINT DF_candidate_profiles_first_name DEFAULT (N''),
        last_name               NVARCHAR(200) NOT NULL CONSTRAINT DF_candidate_profiles_last_name DEFAULT (N''),
        email                   NVARCHAR(320) NOT NULL,
        phone                   NVARCHAR(64)  NOT NULL CONSTRAINT DF_candidate_profiles_phone DEFAULT (N''),
        gender                  NVARCHAR(64)  NOT NULL CONSTRAINT DF_candidate_profiles_gender DEFAULT (N'Preferir no decir'),
        birth_date              NVARCHAR(32)  NOT NULL CONSTRAINT DF_candidate_profiles_birth_date DEFAULT (N''),
        city_residence          NVARCHAR(200) NOT NULL CONSTRAINT DF_candidate_profiles_city DEFAULT (N''),
        disability_declaration  NVARCHAR(100) NOT NULL CONSTRAINT DF_candidate_profiles_disability DEFAULT (N'Sin discapacidad'),
        disability_details      NVARCHAR(MAX) NULL,
        is_complete             BIT NOT NULL CONSTRAINT DF_candidate_profiles_is_complete DEFAULT (0),
        updated_at              DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_candidate_profiles_updated_at DEFAULT (SYSDATETIMEOFFSET())
    );
END;
GO

IF OBJECT_ID(N'dbo.vacancy_templates', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_templates (
        id                        NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_templates PRIMARY KEY,
        name                      NVARCHAR(300) NOT NULL,
        title                     NVARCHAR(300) NOT NULL,
        company_name              NVARCHAR(300) NULL,
        area                      NVARCHAR(300) NOT NULL,
        location                  NVARCHAR(300) NOT NULL,
        work_type                 NVARCHAR(64)  NOT NULL,
        contract_type             NVARCHAR(64)  NOT NULL,
        description               NVARCHAR(MAX) NOT NULL,
        requirements              NVARCHAR(MAX) NOT NULL CONSTRAINT DF_vacancy_templates_requirements DEFAULT (N'[]'),
        selection_process         NVARCHAR(MAX) NOT NULL CONSTRAINT DF_vacancy_templates_selection DEFAULT (N'[]'),
        about_company             NVARCHAR(MAX) NULL,
        about_company_image       NVARCHAR(MAX) NULL,
        benefits                  NVARCHAR(MAX) NOT NULL CONSTRAINT DF_vacancy_templates_benefits DEFAULT (N'[]'),
        measurement_requirements  NVARCHAR(MAX) NOT NULL CONSTRAINT DF_vacancy_templates_measurement DEFAULT (N'[]'),
        required_documents        NVARCHAR(MAX) NOT NULL CONSTRAINT DF_vacancy_templates_documents DEFAULT (N'[]'),
        created_by_user_id        NVARCHAR(128) NULL
            CONSTRAINT FK_vacancy_templates_users REFERENCES dbo.users (id) ON DELETE SET NULL,
        created_at                DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacancy_templates_created_at DEFAULT (SYSDATETIMEOFFSET()),
        updated_at                DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacancy_templates_updated_at DEFAULT (SYSDATETIMEOFFSET())
    );
END;
GO

IF OBJECT_ID(N'dbo.vacancies', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancies (
        id                   NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancies PRIMARY KEY,
        title                NVARCHAR(300) NOT NULL,
        area                 NVARCHAR(300) NOT NULL,
        location             NVARCHAR(300) NOT NULL,
        work_type            NVARCHAR(64)  NOT NULL,
        contract_type        NVARCHAR(64)  NOT NULL,
        description          NVARCHAR(MAX) NOT NULL,
        about_company        NVARCHAR(MAX) NOT NULL,
        about_company_image  NVARCHAR(MAX) NULL,
        exam_access_mode     NVARCHAR(32)  NOT NULL CONSTRAINT DF_vacancies_exam_access_mode DEFAULT (N'all_first_stage'),
        status               NVARCHAR(32)  NOT NULL CONSTRAINT DF_vacancies_status DEFAULT (N'activa'),
        company_name         NVARCHAR(300) NOT NULL,
        company_logo         NVARCHAR(MAX) NULL,
        -- NO ACTION: se pone en NULL desde el código al borrar un usuario.
        created_by_user_id   NVARCHAR(128) NULL
            CONSTRAINT FK_vacancies_users REFERENCES dbo.users (id),
        created_at           DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacancies_created_at DEFAULT (SYSDATETIMEOFFSET()),
        updated_at           DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacancies_updated_at DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_vacancies_status ON dbo.vacancies (status);
END;
GO

IF OBJECT_ID(N'dbo.vacancy_requirements', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_requirements (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_requirements PRIMARY KEY,
        vacancy_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacancy_requirements_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        text        NVARCHAR(MAX) NOT NULL,
        sort_order  INT NOT NULL CONSTRAINT DF_vacancy_requirements_sort DEFAULT (0)
    );
    CREATE INDEX IX_vacancy_requirements_vacancy ON dbo.vacancy_requirements (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.vacancy_benefits', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_benefits (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_benefits PRIMARY KEY,
        vacancy_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacancy_benefits_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        text        NVARCHAR(MAX) NOT NULL,
        sort_order  INT NOT NULL CONSTRAINT DF_vacancy_benefits_sort DEFAULT (0)
    );
    CREATE INDEX IX_vacancy_benefits_vacancy ON dbo.vacancy_benefits (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.vacancy_stages', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_stages (
        id             NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_stages PRIMARY KEY,
        vacancy_id     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacancy_stages_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        name           NVARCHAR(MAX) NOT NULL,
        sort_order     INT NOT NULL CONSTRAINT DF_vacancy_stages_sort DEFAULT (0),
        is_base_stage  BIT NOT NULL CONSTRAINT DF_vacancy_stages_base DEFAULT (0)
    );
    CREATE INDEX IX_vacancy_stages_vacancy ON dbo.vacancy_stages (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.vacancy_required_documents', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_required_documents (
        id            NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_required_documents PRIMARY KEY,
        vacancy_id    NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacancy_required_documents_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        name          NVARCHAR(500) NOT NULL,
        is_mandatory  BIT NOT NULL CONSTRAINT DF_vacancy_required_documents_mandatory DEFAULT (1),
        sort_order    INT NOT NULL CONSTRAINT DF_vacancy_required_documents_sort DEFAULT (0)
    );
    CREATE INDEX IX_vacancy_req_docs_vacancy ON dbo.vacancy_required_documents (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.measurement_requirements', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.measurement_requirements (
        id                  NVARCHAR(128) NOT NULL CONSTRAINT PK_measurement_requirements PRIMARY KEY,
        vacancy_id          NVARCHAR(128) NOT NULL
            CONSTRAINT FK_measurement_requirements_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        skill_name          NVARCHAR(300) NOT NULL,
        category            NVARCHAR(32)  NOT NULL,
        description         NVARCHAR(MAX) NULL,
        min_score_expected  INT NOT NULL CONSTRAINT DF_measurement_requirements_min DEFAULT (3),
        is_mandatory        BIT NOT NULL CONSTRAINT DF_measurement_requirements_mandatory DEFAULT (1),
        sort_order          INT NOT NULL CONSTRAINT DF_measurement_requirements_sort DEFAULT (0)
    );
    CREATE INDEX IX_measurement_reqs_vacancy ON dbo.measurement_requirements (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.vacancy_exams', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.vacancy_exams (
        id           NVARCHAR(128) NOT NULL CONSTRAINT PK_vacancy_exams PRIMARY KEY,
        vacancy_id   NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacancy_exams_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        title        NVARCHAR(300) NOT NULL,
        description  NVARCHAR(MAX) NULL,
        is_enabled   BIT NOT NULL CONSTRAINT DF_vacancy_exams_enabled DEFAULT (1),
        sort_order   INT NOT NULL CONSTRAINT DF_vacancy_exams_sort DEFAULT (0),
        created_at   DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacancy_exams_created_at DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_vacancy_exams_vacancy ON dbo.vacancy_exams (vacancy_id);
END;
GO

IF OBJECT_ID(N'dbo.exam_questions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.exam_questions (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_exam_questions PRIMARY KEY,
        exam_id     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_questions_exams REFERENCES dbo.vacancy_exams (id) ON DELETE CASCADE,
        text        NVARCHAR(MAX) NOT NULL,
        type        NVARCHAR(32)  NOT NULL,
        points      INT NOT NULL CONSTRAINT DF_exam_questions_points DEFAULT (10),
        sort_order  INT NOT NULL CONSTRAINT DF_exam_questions_sort DEFAULT (0)
    );
    CREATE INDEX IX_exam_questions_exam ON dbo.exam_questions (exam_id);
END;
GO

IF OBJECT_ID(N'dbo.exam_question_options', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.exam_question_options (
        id           NVARCHAR(128) NOT NULL CONSTRAINT PK_exam_question_options PRIMARY KEY,
        question_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_question_options_questions REFERENCES dbo.exam_questions (id) ON DELETE CASCADE,
        label        NVARCHAR(1000) NOT NULL,
        is_correct   BIT NOT NULL CONSTRAINT DF_exam_question_options_correct DEFAULT (0),
        sort_order   INT NOT NULL CONSTRAINT DF_exam_question_options_sort DEFAULT (0)
    );
    CREATE INDEX IX_exam_options_question ON dbo.exam_question_options (question_id);
END;
GO

IF OBJECT_ID(N'dbo.job_applications', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.job_applications (
        id                          NVARCHAR(128) NOT NULL CONSTRAINT PK_job_applications PRIMARY KEY,
        vacancy_id                  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_job_applications_vacancies REFERENCES dbo.vacancies (id) ON DELETE CASCADE,
        candidate_id                NVARCHAR(128) NOT NULL
            CONSTRAINT FK_job_applications_users REFERENCES dbo.users (id) ON DELETE CASCADE,
        candidate_profile_snapshot  NVARCHAR(MAX) NOT NULL,
        current_stage_index         INT NOT NULL CONSTRAINT DF_job_applications_stage DEFAULT (0),
        status                      NVARCHAR(64) NOT NULL CONSTRAINT DF_job_applications_status DEFAULT (N'Postulado'),
        match_score_percentage      INT NOT NULL CONSTRAINT DF_job_applications_match DEFAULT (0),
        notes                       NVARCHAR(MAX) NULL,
        submitted_at                DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_job_applications_submitted DEFAULT (SYSDATETIMEOFFSET()),
        updated_at                  DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_job_applications_updated DEFAULT (SYSDATETIMEOFFSET()),
        CONSTRAINT UQ_application_vacancy_candidate UNIQUE (vacancy_id, candidate_id)
    );
    CREATE INDEX IX_applications_vacancy ON dbo.job_applications (vacancy_id);
    CREATE INDEX IX_applications_candidate ON dbo.job_applications (candidate_id);
END;
GO

IF OBJECT_ID(N'dbo.application_measurement_answers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.application_measurement_answers (
        id              NVARCHAR(128) NOT NULL CONSTRAINT PK_application_measurement_answers PRIMARY KEY,
        application_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_app_measurement_answers_apps REFERENCES dbo.job_applications (id) ON DELETE CASCADE,
        requirement_id  NVARCHAR(128) NOT NULL,
        skill_name      NVARCHAR(300) NOT NULL,
        score           INT NOT NULL CONSTRAINT DF_app_measurement_answers_score DEFAULT (0)
    );
    CREATE INDEX IX_app_measurement_answers_app ON dbo.application_measurement_answers (application_id);
END;
GO

IF OBJECT_ID(N'dbo.application_documents', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.application_documents (
        id                   NVARCHAR(128) NOT NULL CONSTRAINT PK_application_documents PRIMARY KEY,
        application_id       NVARCHAR(128) NOT NULL
            CONSTRAINT FK_application_documents_apps REFERENCES dbo.job_applications (id) ON DELETE CASCADE,
        document_id          NVARCHAR(128) NOT NULL,
        document_name        NVARCHAR(500) NOT NULL,
        file_name            NVARCHAR(500) NOT NULL,
        file_size            NVARCHAR(64)  NOT NULL,
        file_url             NVARCHAR(MAX) NOT NULL,
        storage_provider     NVARCHAR(32)  NOT NULL CONSTRAINT DF_application_documents_storage DEFAULT (N'local'),
        status               NVARCHAR(64)  NOT NULL CONSTRAINT DF_application_documents_status DEFAULT (N'Pendiente de revisión'),
        comentario_rechazo   NVARCHAR(MAX) NULL,
        resubmitted_at       DATETIMEOFFSET(3) NULL,
        -- NO ACTION: se pone en NULL desde el código al borrar un usuario.
        reviewed_by_user_id  NVARCHAR(128) NULL
            CONSTRAINT FK_application_documents_reviewer REFERENCES dbo.users (id),
        updated_at           DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_application_documents_updated DEFAULT (SYSDATETIMEOFFSET()),
        CONSTRAINT UQ_app_doc_app_document UNIQUE (application_id, document_id)
    );
    CREATE INDEX IX_app_docs_app ON dbo.application_documents (application_id);
END;
GO

IF OBJECT_ID(N'dbo.exam_submissions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.exam_submissions (
        id                          NVARCHAR(128) NOT NULL CONSTRAINT PK_exam_submissions PRIMARY KEY,
        application_id              NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_submissions_apps REFERENCES dbo.job_applications (id) ON DELETE CASCADE,
        -- NO ACTION: las entregas de un examen eliminado se borran desde el código.
        exam_id                     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_submissions_exams REFERENCES dbo.vacancy_exams (id),
        exam_title                  NVARCHAR(300) NOT NULL,
        total_score                 INT NOT NULL CONSTRAINT DF_exam_submissions_total DEFAULT (0),
        max_score                   INT NOT NULL CONSTRAINT DF_exam_submissions_max DEFAULT (0),
        needs_manual_review         BIT NOT NULL CONSTRAINT DF_exam_submissions_review DEFAULT (0),
        warnings_count              INT NOT NULL CONSTRAINT DF_exam_submissions_warnings DEFAULT (0),
        auto_submitted_by_warnings  BIT NOT NULL CONSTRAINT DF_exam_submissions_auto DEFAULT (0),
        submitted_at                DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_exam_submissions_submitted DEFAULT (SYSDATETIMEOFFSET()),
        graded_at                   DATETIMEOFFSET(3) NULL,
        CONSTRAINT UQ_exam_submission_app_exam UNIQUE (application_id, exam_id)
    );
    CREATE INDEX IX_exam_submissions_app ON dbo.exam_submissions (application_id);
    CREATE INDEX IX_exam_submissions_exam ON dbo.exam_submissions (exam_id);
END;
GO

IF OBJECT_ID(N'dbo.exam_submission_answers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.exam_submission_answers (
        id              NVARCHAR(128) NOT NULL CONSTRAINT PK_exam_submission_answers PRIMARY KEY,
        submission_id   NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_sub_answers_submissions REFERENCES dbo.exam_submissions (id) ON DELETE CASCADE,
        -- NO ACTION: las respuestas de una pregunta eliminada se borran desde el código.
        question_id     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_sub_answers_questions REFERENCES dbo.exam_questions (id),
        text_answer     NVARCHAR(MAX) NULL,
        points_awarded  INT NOT NULL CONSTRAINT DF_exam_sub_answers_points DEFAULT (0)
    );
    CREATE INDEX IX_exam_sub_answers_sub ON dbo.exam_submission_answers (submission_id);
    CREATE INDEX IX_exam_sub_answers_question ON dbo.exam_submission_answers (question_id);
END;
GO

IF OBJECT_ID(N'dbo.exam_submission_selected_options', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.exam_submission_selected_options (
        id                    NVARCHAR(128) NOT NULL CONSTRAINT PK_exam_submission_selected_options PRIMARY KEY,
        submission_answer_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_exam_sub_sel_opts_answers REFERENCES dbo.exam_submission_answers (id) ON DELETE CASCADE,
        -- NO ACTION: se pone en NULL desde el código cuando se recrean las opciones.
        option_id             NVARCHAR(128) NULL
            CONSTRAINT FK_exam_sub_sel_opts_options REFERENCES dbo.exam_question_options (id),
        option_index          INT NOT NULL
    );
    CREATE INDEX IX_exam_sub_sel_opts_answer ON dbo.exam_submission_selected_options (submission_answer_id);
    CREATE INDEX IX_exam_sub_sel_opts_option ON dbo.exam_submission_selected_options (option_id);
END;
GO
