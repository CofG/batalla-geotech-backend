-- Pruebas psicométricas: Mini-IPIP y Juicio Situacional.
-- Solo agrega columnas y una tabla nueva. Se puede volver a ejecutar sin problema.

-- Tipo de prueba: standard | mini_ipip | situational_judgment
IF COL_LENGTH(N'reclutamiento.examenes_vacante', N'categoria') IS NULL
    ALTER TABLE reclutamiento.examenes_vacante ADD categoria NVARCHAR(32) NULL;
GO

-- Rasgo que mide cada ítem del Mini-IPIP
IF COL_LENGTH(N'reclutamiento.preguntas_examen', N'rasgo') IS NULL
    ALTER TABLE reclutamiento.preguntas_examen ADD rasgo NVARCHAR(32) NULL;
GO

-- Clave de Juicio Situacional: puntos si se elige como MEJOR o como PEOR (0 a 2)
IF COL_LENGTH(N'reclutamiento.opciones_pregunta', N'puntos_mejor') IS NULL
    ALTER TABLE reclutamiento.opciones_pregunta ADD puntos_mejor INT NULL, puntos_peor INT NULL;
GO

-- Lo que respondió el candidato
IF COL_LENGTH(N'reclutamiento.examen_envio_respuestas', N'valor_likert') IS NULL
    ALTER TABLE reclutamiento.examen_envio_respuestas ADD valor_likert INT NULL, opcion_mejor INT NULL, opcion_peor INT NULL;
GO

-- Resultado de Juicio Situacional
IF COL_LENGTH(N'reclutamiento.examen_envios', N'etiqueta_perfil') IS NULL
    ALTER TABLE reclutamiento.examen_envios ADD etiqueta_perfil NVARCHAR(100) NULL;
GO

-- Resultado de Mini-IPIP por rasgo
IF OBJECT_ID(N'reclutamiento.examen_envio_rasgos', N'U') IS NULL
BEGIN
    CREATE TABLE reclutamiento.examen_envio_rasgos (
        id              NVARCHAR(128) NOT NULL CONSTRAINT PK_examen_envio_rasgos PRIMARY KEY,
        envio_id        NVARCHAR(128) NOT NULL
            CONSTRAINT FK_examen_envio_rasgos_envios REFERENCES reclutamiento.examen_envios (id) ON DELETE CASCADE,
        rasgo           NVARCHAR(32)  NOT NULL,
        etiqueta        NVARCHAR(64)  NOT NULL,
        puntaje         INT NOT NULL,
        puntaje_maximo  INT NOT NULL,
        nivel           NVARCHAR(16)  NOT NULL,  -- Bajo | Medio | Alto
        interpretacion  NVARCHAR(500) NOT NULL,
        orden           INT NOT NULL CONSTRAINT DF_examen_envio_rasgos_orden DEFAULT (0)
    );
    CREATE INDEX IX_examen_envio_rasgos_envio ON reclutamiento.examen_envio_rasgos (envio_id);
END;
GO
