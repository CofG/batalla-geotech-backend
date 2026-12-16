-- 001: Esquema inicial del sistema de reclutamiento (SQL Server / Azure SQL).
-- Idempotente: se puede ejecutar varias veces sin error ni pérdida de datos.
-- La API lo ejecuta sola al iniciar si AUTO_CREATE_TABLES=true (app/core/migraciones.py).
--
-- Todas las tablas van en el esquema "reclutamiento", separadas de las tablas que ya
-- existen en la base (dbo.usuarios, dbo.roles... de Gestión de Usuarios), que no se tocan.
--
-- Aquí NO hay tabla de usuarios: los usuarios, contraseñas y roles viven solo en Gestión de
-- Usuarios (dbo.usuarios / dbo.usuario_roles_sistema, sistema RECLUTAMIENTO). Las columnas
-- usuario_id, candidato_id, creado_por_usuario_id... guardan el dbo.usuarios.usuario_id (INT).
-- No llevan FOREIGN KEY hacia dbo: esas tablas se administran solo a través de su API.
--
-- Nota sobre borrados en cascada: SQL Server no permite dos caminos de cascada hacia
-- la misma tabla. Las relaciones marcadas "NO ACTION" se limpian desde el código
-- (repositories) antes de borrar.

IF SCHEMA_ID(N'reclutamiento') IS NULL EXEC (N'CREATE SCHEMA reclutamiento');
GO

-- ==================== Auditoría y cuentas ====================

IF OBJECT_ID(N'reclutamiento.auditoria', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.auditoria (
        id                NVARCHAR(128) NOT NULL CONSTRAINT PK_auditoria PRIMARY KEY,
        actor_usuario_id  INT NULL,  -- dbo.usuarios.usuario_id (Gestión de Usuarios)
        actor_correo      NVARCHAR(320) NULL,
        accion            NVARCHAR(100) NOT NULL,
        tipo_entidad      NVARCHAR(64)  NOT NULL,
        entidad_id        NVARCHAR(128) NULL,
        detalles          NVARCHAR(MAX) NULL,
        direccion_ip      NVARCHAR(64)  NULL,
        creado_en         DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_auditoria_creado_en DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_auditoria_actor ON reclutamiento.auditoria (actor_usuario_id);
    CREATE INDEX IX_auditoria_entidad ON reclutamiento.auditoria (tipo_entidad, entidad_id);
    CREATE INDEX IX_auditoria_creado_en ON reclutamiento.auditoria (creado_en);
END;
GO

-- Códigos para restablecer la contraseña de un candidato (solo se guarda el hash).
IF OBJECT_ID(N'reclutamiento.tokens_recuperacion', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.tokens_recuperacion (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_tokens_recuperacion PRIMARY KEY,
        usuario_id  INT NOT NULL,  -- dbo.usuarios.usuario_id (Gestión de Usuarios)
        hash_token  NVARCHAR(128) NOT NULL CONSTRAINT UQ_tokens_recuperacion_hash UNIQUE,
        expira_en   DATETIMEOFFSET(3) NOT NULL,
        usado_en    DATETIMEOFFSET(3) NULL,
        creado_en   DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_tokens_recuperacion_creado_en DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_tokens_recuperacion_usuario ON reclutamiento.tokens_recuperacion (usuario_id);
END;
GO

-- Datos del postulante que no existen en Gestión de Usuarios.
IF OBJECT_ID(N'reclutamiento.perfiles_candidato', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.perfiles_candidato (
        id                        NVARCHAR(128) NOT NULL CONSTRAINT PK_perfiles_candidato PRIMARY KEY,
        usuario_id                INT NOT NULL
            CONSTRAINT UQ_perfiles_candidato_usuario UNIQUE,  -- dbo.usuarios.usuario_id (Gestión de Usuarios)
        nombres                   NVARCHAR(200) NOT NULL CONSTRAINT DF_perfiles_candidato_nombres DEFAULT (N''),
        apellidos                 NVARCHAR(200) NOT NULL CONSTRAINT DF_perfiles_candidato_apellidos DEFAULT (N''),
        correo                    NVARCHAR(320) NOT NULL,
        telefono                  NVARCHAR(64)  NOT NULL CONSTRAINT DF_perfiles_candidato_telefono DEFAULT (N''),
        genero                    NVARCHAR(64)  NOT NULL CONSTRAINT DF_perfiles_candidato_genero DEFAULT (N'Preferir no decir'),
        fecha_nacimiento          NVARCHAR(32)  NOT NULL CONSTRAINT DF_perfiles_candidato_fecha_nac DEFAULT (N''),
        ciudad_residencia         NVARCHAR(200) NOT NULL CONSTRAINT DF_perfiles_candidato_ciudad DEFAULT (N''),
        declaracion_discapacidad  NVARCHAR(100) NOT NULL CONSTRAINT DF_perfiles_candidato_discapacidad DEFAULT (N'Sin discapacidad'),
        detalle_discapacidad      NVARCHAR(MAX) NULL,
        esta_completo             BIT NOT NULL CONSTRAINT DF_perfiles_candidato_completo DEFAULT (0),
        actualizado_en            DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_perfiles_candidato_actualizado_en DEFAULT (SYSDATETIMEOFFSET())
    );
END;
GO

-- ==================== Vacantes ====================

-- Plantillas para crear vacantes rápido. Las listas se guardan como JSON.
IF OBJECT_ID(N'reclutamiento.plantillas_vacante', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.plantillas_vacante (
        id                     NVARCHAR(128) NOT NULL CONSTRAINT PK_plantillas_vacante PRIMARY KEY,
        nombre                 NVARCHAR(300) NOT NULL,
        titulo                 NVARCHAR(300) NOT NULL,
        nombre_empresa         NVARCHAR(300) NULL,
        area                   NVARCHAR(300) NOT NULL,
        ubicacion              NVARCHAR(300) NOT NULL,
        modalidad              NVARCHAR(64)  NOT NULL,
        tipo_contrato          NVARCHAR(64)  NOT NULL,
        descripcion            NVARCHAR(MAX) NOT NULL,
        requisitos             NVARCHAR(MAX) NOT NULL CONSTRAINT DF_plantillas_vacante_requisitos DEFAULT (N'[]'),
        proceso_seleccion      NVARCHAR(MAX) NOT NULL CONSTRAINT DF_plantillas_vacante_proceso DEFAULT (N'[]'),
        sobre_empresa          NVARCHAR(MAX) NULL,
        imagen_sobre_empresa   NVARCHAR(MAX) NULL,
        beneficios             NVARCHAR(MAX) NOT NULL CONSTRAINT DF_plantillas_vacante_beneficios DEFAULT (N'[]'),
        requisitos_medicion    NVARCHAR(MAX) NOT NULL CONSTRAINT DF_plantillas_vacante_medicion DEFAULT (N'[]'),
        documentos_requeridos  NVARCHAR(MAX) NOT NULL CONSTRAINT DF_plantillas_vacante_documentos DEFAULT (N'[]'),
        creado_por_usuario_id  INT NULL,  -- dbo.usuarios.usuario_id
        creado_en              DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_plantillas_vacante_creado_en DEFAULT (SYSDATETIMEOFFSET()),
        actualizado_en         DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_plantillas_vacante_actualizado_en DEFAULT (SYSDATETIMEOFFSET())
    );
END;
GO

IF OBJECT_ID(N'reclutamiento.vacantes', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.vacantes (
        id                     NVARCHAR(128) NOT NULL CONSTRAINT PK_vacantes PRIMARY KEY,
        titulo                 NVARCHAR(300) NOT NULL,
        area                   NVARCHAR(300) NOT NULL,
        ubicacion              NVARCHAR(300) NOT NULL,
        modalidad              NVARCHAR(64)  NOT NULL,
        tipo_contrato          NVARCHAR(64)  NOT NULL,
        descripcion            NVARCHAR(MAX) NOT NULL,
        sobre_empresa          NVARCHAR(MAX) NOT NULL,
        imagen_sobre_empresa   NVARCHAR(MAX) NULL,
        modo_acceso_examen     NVARCHAR(32)  NOT NULL CONSTRAINT DF_vacantes_modo_examen DEFAULT (N'all_first_stage'),
        estado                 NVARCHAR(32)  NOT NULL CONSTRAINT DF_vacantes_estado DEFAULT (N'activa'),
        nombre_empresa         NVARCHAR(300) NOT NULL,
        logo_empresa           NVARCHAR(MAX) NULL,
        creado_por_usuario_id  INT NULL,  -- dbo.usuarios.usuario_id
        creado_en              DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacantes_creado_en DEFAULT (SYSDATETIMEOFFSET()),
        actualizado_en         DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_vacantes_actualizado_en DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_vacantes_estado ON reclutamiento.vacantes (estado);
END;
GO

IF OBJECT_ID(N'reclutamiento.vacante_requisitos', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.vacante_requisitos (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_vacante_requisitos PRIMARY KEY,
        vacante_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacante_requisitos_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        texto       NVARCHAR(MAX) NOT NULL,
        orden       INT NOT NULL CONSTRAINT DF_vacante_requisitos_orden DEFAULT (0)
    );
    CREATE INDEX IX_vacante_requisitos_vacante ON reclutamiento.vacante_requisitos (vacante_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.vacante_beneficios', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.vacante_beneficios (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_vacante_beneficios PRIMARY KEY,
        vacante_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacante_beneficios_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        texto       NVARCHAR(MAX) NOT NULL,
        orden       INT NOT NULL CONSTRAINT DF_vacante_beneficios_orden DEFAULT (0)
    );
    CREATE INDEX IX_vacante_beneficios_vacante ON reclutamiento.vacante_beneficios (vacante_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.vacante_etapas', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.vacante_etapas (
        id             NVARCHAR(128) NOT NULL CONSTRAINT PK_vacante_etapas PRIMARY KEY,
        vacante_id     NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacante_etapas_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        nombre         NVARCHAR(MAX) NOT NULL,
        orden          INT NOT NULL CONSTRAINT DF_vacante_etapas_orden DEFAULT (0),
        es_etapa_base  BIT NOT NULL CONSTRAINT DF_vacante_etapas_base DEFAULT (0)
    );
    CREATE INDEX IX_vacante_etapas_vacante ON reclutamiento.vacante_etapas (vacante_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.vacante_documentos_requeridos', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.vacante_documentos_requeridos (
        id              NVARCHAR(128) NOT NULL CONSTRAINT PK_vacante_documentos_requeridos PRIMARY KEY,
        vacante_id      NVARCHAR(128) NOT NULL
            CONSTRAINT FK_vacante_documentos_requeridos_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        nombre          NVARCHAR(500) NOT NULL,
        es_obligatorio  BIT NOT NULL CONSTRAINT DF_vacante_documentos_requeridos_obligatorio DEFAULT (1),
        orden           INT NOT NULL CONSTRAINT DF_vacante_documentos_requeridos_orden DEFAULT (0)
    );
    CREATE INDEX IX_vacante_documentos_requeridos_vacante ON reclutamiento.vacante_documentos_requeridos (vacante_id);
END;
GO

-- Habilidades que el candidato autoevalúa al postular (puntaje de 0 a 5).
IF OBJECT_ID(N'reclutamiento.requisitos_medicion', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.requisitos_medicion (
        id                       NVARCHAR(128) NOT NULL CONSTRAINT PK_requisitos_medicion PRIMARY KEY,
        vacante_id               NVARCHAR(128) NOT NULL
            CONSTRAINT FK_requisitos_medicion_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        habilidad                NVARCHAR(300) NOT NULL,
        categoria                NVARCHAR(32)  NOT NULL,
        descripcion              NVARCHAR(MAX) NULL,
        puntaje_minimo_esperado  INT NOT NULL CONSTRAINT DF_requisitos_medicion_minimo DEFAULT (3),
        es_obligatorio           BIT NOT NULL CONSTRAINT DF_requisitos_medicion_obligatorio DEFAULT (1),
        orden                    INT NOT NULL CONSTRAINT DF_requisitos_medicion_orden DEFAULT (0)
    );
    CREATE INDEX IX_requisitos_medicion_vacante ON reclutamiento.requisitos_medicion (vacante_id);
END;
GO

-- ==================== Exámenes ====================

IF OBJECT_ID(N'reclutamiento.examenes_vacante', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.examenes_vacante (
        id               NVARCHAR(128) NOT NULL CONSTRAINT PK_examenes_vacante PRIMARY KEY,
        vacante_id       NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examenes_vacante_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        titulo           NVARCHAR(300) NOT NULL,
        descripcion      NVARCHAR(MAX) NULL,
        esta_habilitado  BIT NOT NULL CONSTRAINT DF_examenes_vacante_habilitado DEFAULT (1),
        orden            INT NOT NULL CONSTRAINT DF_examenes_vacante_orden DEFAULT (0),
        creado_en        DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_examenes_vacante_creado_en DEFAULT (SYSDATETIMEOFFSET())
    );
    CREATE INDEX IX_examenes_vacante_vacante ON reclutamiento.examenes_vacante (vacante_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.preguntas_examen', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.preguntas_examen (
        id          NVARCHAR(128) NOT NULL CONSTRAINT PK_preguntas_examen PRIMARY KEY,
        examen_id   NVARCHAR(128) NOT NULL
            CONSTRAINT FK_preguntas_examen_examenes REFERENCES reclutamiento.examenes_vacante (id) ON DELETE CASCADE,
        texto       NVARCHAR(MAX) NOT NULL,
        tipo        NVARCHAR(32)  NOT NULL,
        puntos      INT NOT NULL CONSTRAINT DF_preguntas_examen_puntos DEFAULT (10),
        orden       INT NOT NULL CONSTRAINT DF_preguntas_examen_orden DEFAULT (0)
    );
    CREATE INDEX IX_preguntas_examen_examen ON reclutamiento.preguntas_examen (examen_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.opciones_pregunta', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.opciones_pregunta (
        id           NVARCHAR(128) NOT NULL CONSTRAINT PK_opciones_pregunta PRIMARY KEY,
        pregunta_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_opciones_pregunta_preguntas REFERENCES reclutamiento.preguntas_examen (id) ON DELETE CASCADE,
        texto        NVARCHAR(1000) NOT NULL,
        es_correcta  BIT NOT NULL CONSTRAINT DF_opciones_pregunta_correcta DEFAULT (0),
        orden        INT NOT NULL CONSTRAINT DF_opciones_pregunta_orden DEFAULT (0)
    );
    CREATE INDEX IX_opciones_pregunta_pregunta ON reclutamiento.opciones_pregunta (pregunta_id);
END;
GO

-- ==================== Postulaciones ====================

IF OBJECT_ID(N'reclutamiento.postulaciones', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.postulaciones (
        id                       NVARCHAR(128) NOT NULL CONSTRAINT PK_postulaciones PRIMARY KEY,
        vacante_id               NVARCHAR(128) NOT NULL
            CONSTRAINT FK_postulaciones_vacantes REFERENCES reclutamiento.vacantes (id) ON DELETE CASCADE,
        candidato_id             INT NOT NULL,  -- dbo.usuarios.usuario_id del candidato
        copia_perfil_candidato   NVARCHAR(MAX) NOT NULL,  -- JSON: perfil del candidato al momento de postular
        indice_etapa_actual      INT NOT NULL CONSTRAINT DF_postulaciones_etapa DEFAULT (0),
        estado                   NVARCHAR(64) NOT NULL CONSTRAINT DF_postulaciones_estado DEFAULT (N'Postulado'),
        porcentaje_coincidencia  INT NOT NULL CONSTRAINT DF_postulaciones_coincidencia DEFAULT (0),
        notas                    NVARCHAR(MAX) NULL,
        enviado_en               DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_postulaciones_enviado_en DEFAULT (SYSDATETIMEOFFSET()),
        actualizado_en           DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_postulaciones_actualizado_en DEFAULT (SYSDATETIMEOFFSET()),
        CONSTRAINT UQ_postulaciones_vacante_candidato UNIQUE (vacante_id, candidato_id)
    );
    CREATE INDEX IX_postulaciones_vacante ON reclutamiento.postulaciones (vacante_id);
    CREATE INDEX IX_postulaciones_candidato ON reclutamiento.postulaciones (candidato_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.postulacion_respuestas_medicion', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.postulacion_respuestas_medicion (
        id              NVARCHAR(128) NOT NULL CONSTRAINT PK_postulacion_respuestas_medicion PRIMARY KEY,
        postulacion_id  NVARCHAR(128) NOT NULL
            CONSTRAINT FK_postulacion_respuestas_medicion_postulaciones REFERENCES reclutamiento.postulaciones (id) ON DELETE CASCADE,
        requisito_id    NVARCHAR(128) NOT NULL,
        habilidad       NVARCHAR(300) NOT NULL,
        puntaje         INT NOT NULL CONSTRAINT DF_postulacion_respuestas_medicion_puntaje DEFAULT (0)
    );
    CREATE INDEX IX_postulacion_respuestas_medicion_postulacion ON reclutamiento.postulacion_respuestas_medicion (postulacion_id);
END;
GO

-- Documentos subidos por el candidato. El archivo va en disco (ARCHIVOS_DIR); aquí solo su referencia.
IF OBJECT_ID(N'reclutamiento.postulacion_documentos', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.postulacion_documentos (
        id                        NVARCHAR(128) NOT NULL CONSTRAINT PK_postulacion_documentos PRIMARY KEY,
        postulacion_id            NVARCHAR(128) NOT NULL
            CONSTRAINT FK_postulacion_documentos_postulaciones REFERENCES reclutamiento.postulaciones (id) ON DELETE CASCADE,
        documento_id              NVARCHAR(128) NOT NULL,
        nombre_documento          NVARCHAR(500) NOT NULL,
        nombre_archivo            NVARCHAR(500) NOT NULL,
        tamano_archivo            NVARCHAR(64)  NOT NULL,
        url_archivo               NVARCHAR(MAX) NOT NULL,  -- "archivo:<ruta>" dentro de ARCHIVOS_DIR
        proveedor_almacenamiento  NVARCHAR(32)  NOT NULL CONSTRAINT DF_postulacion_documentos_proveedor DEFAULT (N'local'),
        estado                    NVARCHAR(64)  NOT NULL CONSTRAINT DF_postulacion_documentos_estado DEFAULT (N'Pendiente de revisión'),
        comentario_rechazo        NVARCHAR(MAX) NULL,
        reenviado_en              DATETIMEOFFSET(3) NULL,
        revisado_por_usuario_id   INT NULL,  -- dbo.usuarios.usuario_id del revisor
        actualizado_en            DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_postulacion_documentos_actualizado_en DEFAULT (SYSDATETIMEOFFSET()),
        CONSTRAINT UQ_postulacion_documentos_postulacion_documento UNIQUE (postulacion_id, documento_id)
    );
    CREATE INDEX IX_postulacion_documentos_postulacion ON reclutamiento.postulacion_documentos (postulacion_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.examen_envios', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.examen_envios (
        id                             NVARCHAR(128) NOT NULL CONSTRAINT PK_examen_envios PRIMARY KEY,
        postulacion_id                 NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envios_postulaciones REFERENCES reclutamiento.postulaciones (id) ON DELETE CASCADE,
        -- NO ACTION: los envíos de un examen eliminado se borran desde el código.
        examen_id                      NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envios_examenes REFERENCES reclutamiento.examenes_vacante (id),
        titulo_examen                  NVARCHAR(300) NOT NULL,
        puntaje_total                  INT NOT NULL CONSTRAINT DF_examen_envios_total DEFAULT (0),
        puntaje_maximo                 INT NOT NULL CONSTRAINT DF_examen_envios_maximo DEFAULT (0),
        requiere_revision_manual       BIT NOT NULL CONSTRAINT DF_examen_envios_revision DEFAULT (0),
        cantidad_advertencias          INT NOT NULL CONSTRAINT DF_examen_envios_advertencias DEFAULT (0),
        enviado_auto_por_advertencias  BIT NOT NULL CONSTRAINT DF_examen_envios_auto DEFAULT (0),
        enviado_en                     DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_examen_envios_enviado_en DEFAULT (SYSDATETIMEOFFSET()),
        calificado_en                  DATETIMEOFFSET(3) NULL,
        CONSTRAINT UQ_examen_envios_postulacion_examen UNIQUE (postulacion_id, examen_id)
    );
    CREATE INDEX IX_examen_envios_postulacion ON reclutamiento.examen_envios (postulacion_id);
    CREATE INDEX IX_examen_envios_examen ON reclutamiento.examen_envios (examen_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.examen_envio_respuestas', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.examen_envio_respuestas (
        id                NVARCHAR(128) NOT NULL CONSTRAINT PK_examen_envio_respuestas PRIMARY KEY,
        envio_id          NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envio_respuestas_envios REFERENCES reclutamiento.examen_envios (id) ON DELETE CASCADE,
        -- NO ACTION: las respuestas de una pregunta eliminada se borran desde el código.
        pregunta_id       NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envio_respuestas_preguntas REFERENCES reclutamiento.preguntas_examen (id),
        respuesta_texto   NVARCHAR(MAX) NULL,
        puntos_otorgados  INT NOT NULL CONSTRAINT DF_examen_envio_respuestas_puntos DEFAULT (0)
    );
    CREATE INDEX IX_examen_envio_respuestas_envio ON reclutamiento.examen_envio_respuestas (envio_id);
    CREATE INDEX IX_examen_envio_respuestas_pregunta ON reclutamiento.examen_envio_respuestas (pregunta_id);
END;
GO

IF OBJECT_ID(N'reclutamiento.examen_envio_opciones', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.examen_envio_opciones (
        id                   NVARCHAR(128) NOT NULL CONSTRAINT PK_examen_envio_opciones PRIMARY KEY,
        respuesta_envio_id   NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envio_opciones_respuestas REFERENCES reclutamiento.examen_envio_respuestas (id) ON DELETE CASCADE,
        -- NO ACTION: se pone en NULL desde el código cuando se recrean las opciones.
        opcion_id            NVARCHAR(128) NULL
            CONSTRAINT FK_examen_envio_opciones_opciones REFERENCES reclutamiento.opciones_pregunta (id),
        indice_opcion        INT NOT NULL
    );
    CREATE INDEX IX_examen_envio_opciones_respuesta ON reclutamiento.examen_envio_opciones (respuesta_envio_id);
    CREATE INDEX IX_examen_envio_opciones_opcion ON reclutamiento.examen_envio_opciones (opcion_id);
END;
GO
