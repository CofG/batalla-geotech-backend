import dotenv from 'dotenv';
dotenv.config();

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { closePool, execute, insertRows, queryOne, withTransaction, type Tx } from './index.ts';
import { runMigrations } from './migrate.ts';

const COMPANY_NAME = (process.env['VITE_COMPANY_NAME'] ?? 'BATALLA GEOTECH').trim() || 'BATALLA GEOTECH';
const ABOUT_IMAGE = '/assets/aistudio/sobre-nosotros-batalla-geotech.jpg_b4dc866c.jpeg';
const ISOTIPO = '/assets/aistudio/isotipo-batalla-geotech.jpg_d8f7970e.jpeg';
const DEFAULT_ABOUT = `En ${COMPANY_NAME} somos especialistas en ingeniería geotécnica, estabilización de taludes, perforación diamantina, cimentaciones profundas e infraestructura de alta complejidad. Nuestro equipo multidisciplinario combina rigor técnico en campo, equipamiento moderno y los más altos estándares de seguridad y calidad en cada proyecto.`;

/** Inserta las filas cuyo id todavía no existe (se puede ejecutar varias veces). */
async function insertIfMissing(
  tx: Tx,
  table: string,
  rows: Record<string, unknown> | Record<string, unknown>[]
) {
  for (const row of Array.isArray(rows) ? rows : [rows]) {
    const exists = await queryOne(`SELECT TOP 1 id FROM dbo.[${table}] WHERE id = @id`, { id: row.id }, tx);
    if (!exists) await insertRows(table, [row], tx);
  }
}

/** Carga las convocatorias y la plantilla de ejemplo. */
export async function runSeed(): Promise<void> {
  await withTransaction(async (tx) => {

    await insertIfMissing(tx, 'vacancy_templates', {
        id: 'tpl-ti-estandar',
        name: 'Plantilla Estándar - Perfil Ingeniería / TI',
        title: 'Especialista / Coordinador Técnico',
        companyName: COMPANY_NAME,
        area: 'Gerencia de Ingeniería y Tecnología',
        location: 'Lima, Perú',
        workType: 'Híbrido',
        contractType: 'Tiempo Completo',
        description:
          'Buscamos un/a profesional para liderar el análisis, diseño y seguimiento de soluciones técnicas y proyectos operativos.',
        requirements: [
          'Profesional egresado o titulado en Ingeniería Civil, Geotecnia, Sistemas o afines.',
          'Experiencia mínima de 2 años en el puesto o funciones similares.',
          'Manejo de herramientas analíticas y reportes de gestión.',
        ],
        selectionProcess: [
          'Postulación en plataforma',
          'Revisión de CV y Récord de Notas',
          'Entrevista técnica con el área usuaria.',
          'Entrevista con RR. HH. y propuesta económica.',
        ],
        aboutCompany: DEFAULT_ABOUT,
        aboutCompanyImage: ABOUT_IMAGE,
        benefits: [
          'Ingreso a planilla con todos los beneficios de ley.',
          'Seguro de Salud EPS.',
          'Modalidad híbrida y capacitaciones continuas.',
        ],
        requiredDocuments: [
          { id: 'tpl-doc-1', name: 'Currículum Vitae (CV) actualizado', isMandatory: true },
          { id: 'tpl-doc-2', name: 'Certificados / Récord académico', isMandatory: true },
        ],
        measurementRequirements: [
          {
            id: 'tpl-req-1',
            vacancyId: '',
            skillName: 'MS Office (Excel Avanzado)',
            category: 'herramienta',
            description: 'Tablas dinámicas, reportes y análisis de datos',
            minScoreExpected: 4,
            isMandatory: true,
          },
          {
            id: 'tpl-req-2',
            vacancyId: '',
            skillName: 'Bases de Datos SQL',
            category: 'tecnica',
            description: 'Consultas y extracción de información',
            minScoreExpected: 3,
            isMandatory: true,
          },
        ],
      });

    // Vacancy 1
    await insertIfMissing(tx, 'vacancies', {
        id: 'vac-001',
        title: 'Coordinador/a de Tecnología y Planificación de Red de Acceso',
        area: 'Gerencia de Ingeniería & Tecnología',
        location: 'Lima, Perú (Sede Central + Visita a Campo)',
        workType: 'Híbrido',
        contractType: 'Tiempo Completo',
        companyName: COMPANY_NAME,
        companyLogo: ISOTIPO,
        aboutCompany: DEFAULT_ABOUT,
        aboutCompanyImage: ABOUT_IMAGE,
        description:
          'Buscamos un/a Coordinador/a de Tecnología y Planificación de Red de Acceso con alta capacidad analítica y liderazgo para supervisar la arquitectura, dimensionamiento y despliegue de proyectos de infraestructura y geotecnia.\n\nSerás responsable de coordinar con los equipos de ingeniería civil, contratistas y clientes corporativos para asegurar que los diseños técnicos cumplan con las especificaciones del proyecto y los niveles de servicio requeridos.',
        examAccessMode: 'all_first_stage',
        status: 'activa',
      });

    await insertIfMissing(tx, 'vacancy_requirements', [
        { id: 'vr-101', vacancyId: 'vac-001', sortOrder: 0, text: 'Titulado/a y Colegiado/a en Ingeniería Civil, Telecomunicaciones, Geotecnia o Sistemas.' },
        { id: 'vr-102', vacancyId: 'vac-001', sortOrder: 1, text: 'Mínimo 3 años de experiencia en planificación y control técnico de proyectos de ingeniería.' },
        { id: 'vr-103', vacancyId: 'vac-001', sortOrder: 2, text: 'Dominio demostrado de herramientas GIS (MapInfo, ArcGIS, QGIS) para dimensionamiento espacial.' },
        { id: 'vr-104', vacancyId: 'vac-001', sortOrder: 3, text: 'Manejo avanzado de herramientas de análisis de datos (Python, SQL) para optimización.' },
        { id: 'vr-105', vacancyId: 'vac-001', sortOrder: 4, text: 'Manejo de MS Office a nivel profesional (Excel Avanzado para modelos presupuestales y dashboards).' },
        { id: 'vr-106', vacancyId: 'vac-001', sortOrder: 5, text: 'Inglés técnico intermedio-avanzado (lectura de especificaciones técnicas).' },
      ]);

    await insertIfMissing(tx, 'vacancy_benefits', [
        { id: 'vb-101', vacancyId: 'vac-001', sortOrder: 0, text: 'Sueldo competitivo acorde al mercado + Bonos por cumplimiento de proyectos.' },
        { id: 'vb-102', vacancyId: 'vac-001', sortOrder: 1, text: 'Ingreso a planilla desde el primer día con todos los beneficios de ley (CTS, Gratificaciones, Vacaciones).' },
        { id: 'vb-103', vacancyId: 'vac-001', sortOrder: 2, text: 'Seguro de Salud EPS cubierto al 80% para titular y derechohabientes.' },
        { id: 'vb-104', vacancyId: 'vac-001', sortOrder: 3, text: 'Horario híbrido flexible (3 días oficina / 2 días remoto).' },
        { id: 'vb-105', vacancyId: 'vac-001', sortOrder: 4, text: 'Capacitaciones continuas y certificaciones pagadas por la empresa.' },
      ]);

    await insertIfMissing(tx, 'vacancy_stages', [
        { id: 'vs-101', vacancyId: 'vac-001', sortOrder: 0, isBaseStage: true, name: 'Postulación en plataforma' },
        { id: 'vs-102', vacancyId: 'vac-001', sortOrder: 1, isBaseStage: true, name: 'Revisión de CV y Récord de Notas' },
        { id: 'vs-103', vacancyId: 'vac-001', sortOrder: 2, isBaseStage: false, name: 'Evaluación técnica práctica (Análisis de datos y diseño en MapInfo).' },
        { id: 'vs-104', vacancyId: 'vac-001', sortOrder: 3, isBaseStage: false, name: 'Entrevista técnica con Liderazgo de Área y Recursos Humanos.' },
        { id: 'vs-105', vacancyId: 'vac-001', sortOrder: 4, isBaseStage: false, name: 'Entrevista final de ajuste cultural y propuesta económica.' },
      ]);

    await insertIfMissing(tx, 'vacancy_required_documents', [
        { id: 'doc-101', vacancyId: 'vac-001', name: 'Currículum Vitae (CV) actualizado', isMandatory: true, sortOrder: 0 },
        { id: 'doc-102', vacancyId: 'vac-001', name: 'Certificados / Récord académico', isMandatory: true, sortOrder: 1 },
      ]);

    await insertIfMissing(tx, 'measurement_requirements', [
        { id: 'req-101', vacancyId: 'vac-001', skillName: 'Manejo de MS Office (Excel Avanzado)', category: 'herramienta', description: 'Manejo de tablas dinámicas, PowerQuery, macros básicas y modelos financieros.', minScoreExpected: 4, isMandatory: true, sortOrder: 0 },
        { id: 'req-102', vacancyId: 'vac-001', skillName: 'MapInfo / Software GIS de Redes', category: 'herramienta', description: 'Diseño espacial de trazas de fibra óptica, cobertura de celdas y georreferenciación.', minScoreExpected: 4, isMandatory: true, sortOrder: 1 },
        { id: 'req-103', vacancyId: 'vac-001', skillName: 'Programación en Python (Data Automation)', category: 'tecnica', description: 'Automatización de reportes, procesamiento de archivos log y análisis de datos.', minScoreExpected: 3, isMandatory: false, sortOrder: 2 },
        { id: 'req-104', vacancyId: 'vac-001', skillName: 'Bases de Datos SQL', category: 'tecnica', description: 'Consultas complejas (JOINs, aggregations) para inventarios de red.', minScoreExpected: 3, isMandatory: true, sortOrder: 3 },
        { id: 'req-105', vacancyId: 'vac-001', skillName: 'Redes de Telecomunicaciones & Acceso', category: 'tecnica', description: 'Conocimientos sólidos en tecnologías FTTH, PON, enlaces Microondas y MPLS.', minScoreExpected: 4, isMandatory: true, sortOrder: 4 },
        { id: 'req-106', vacancyId: 'vac-001', skillName: 'Inglés Técnico', category: 'idioma', description: 'Comprensión de datasheets técnicos de marcas como Huawei, ZTE, Cisco.', minScoreExpected: 3, isMandatory: true, sortOrder: 5 },
      ]);

    await insertIfMissing(tx, 'vacancy_exams', [
        { id: 'exam-101', vacancyId: 'vac-001', title: 'Prueba 1: Conocimientos de Excel & SQL', description: 'Evaluación técnica rápida de selección única y múltiple con calificación automática.', isEnabled: true, sortOrder: 0 },
        { id: 'exam-102', vacancyId: 'vac-001', title: 'Prueba 2: Planificación de Red FTTH (Caso Práctico)', description: 'Pregunta abierta para evaluación del Líder TI / RR. HH.', isEnabled: true, sortOrder: 1 },
      ]);

    await insertIfMissing(tx, 'exam_questions', [
        { id: 'q-101', examId: 'exam-101', text: '¿Qué herramienta de Excel permite consolidar y transformar múltiples fuentes de datos antes de crear una tabla dinámica?', type: 'single_choice', points: 10, sortOrder: 0 },
        { id: 'q-102', examId: 'exam-101', text: 'Selecciona las cláusulas válidas en SQL para filtrar o agrupar registros:', type: 'multiple_choice', points: 10, sortOrder: 1 },
        { id: 'q-201', examId: 'exam-102', text: 'Describe brevemente cómo priorizarías el despliegue de nodos FTTH en una zona urbana con restricciones municipales.', type: 'open_text', points: 20, sortOrder: 0 },
      ]);

    await insertIfMissing(tx, 'exam_question_options', [
        { id: 'opt-101-0', questionId: 'q-101', label: 'Power Query', isCorrect: true, sortOrder: 0 },
        { id: 'opt-101-1', questionId: 'q-101', label: 'Formato Condicional', isCorrect: false, sortOrder: 1 },
        { id: 'opt-101-2', questionId: 'q-101', label: 'Validación de Datos', isCorrect: false, sortOrder: 2 },
        { id: 'opt-101-3', questionId: 'q-101', label: 'Buscar Objetivo', isCorrect: false, sortOrder: 3 },
        { id: 'opt-102-0', questionId: 'q-102', label: 'WHERE', isCorrect: true, sortOrder: 0 },
        { id: 'opt-102-1', questionId: 'q-102', label: 'GROUP BY', isCorrect: true, sortOrder: 1 },
        { id: 'opt-102-2', questionId: 'q-102', label: 'HAVING', isCorrect: true, sortOrder: 2 },
        { id: 'opt-102-3', questionId: 'q-102', label: 'MERGE INTO TABLE', isCorrect: false, sortOrder: 3 },
      ]);

    // Vacancy 2
    await insertIfMissing(tx, 'vacancies', {
        id: 'vac-002',
        title: 'Ingeniero/a de Control de Proyectos de Infraestructura',
        area: 'Gerencia de Operaciones & Obras Civil',
        location: 'Arequipa / Proyecto Antamina',
        workType: 'Presencial',
        contractType: 'Tiempo Completo',
        companyName: COMPANY_NAME,
        companyLogo: ISOTIPO,
        aboutCompany: DEFAULT_ABOUT,
        aboutCompanyImage: ABOUT_IMAGE,
        description:
          'Buscamos un Ingeniero/a de Control de Proyectos encargado de realizar el seguimiento de cronogramas, control de costos (Earned Value Management) e informes de avance de obra en sitio.',
        examAccessMode: 'all_first_stage',
        status: 'activa',
      });

    await insertIfMissing(tx, 'vacancy_requirements', [
        { id: 'vr-201', vacancyId: 'vac-002', sortOrder: 0, text: 'Ingeniero/a Civil o Industrial Titulado.' },
        { id: 'vr-202', vacancyId: 'vac-002', sortOrder: 1, text: 'Mínimo 4 años en gestión de obras civiles o proyectos mineros.' },
        { id: 'vr-203', vacancyId: 'vac-002', sortOrder: 2, text: 'Dominio avanzado de MS Project, Primavera P6 y Excel.' },
      ]);

    await insertIfMissing(tx, 'vacancy_benefits', [
        { id: 'vb-201', vacancyId: 'vac-002', sortOrder: 0, text: 'Planilla completa.' },
        { id: 'vb-202', vacancyId: 'vac-002', sortOrder: 1, text: 'Alojamiento, viáticos y transporte de campamento 100% cubiertos.' },
        { id: 'vb-203', vacancyId: 'vac-002', sortOrder: 2, text: 'SCTR de salud y pensión.' },
      ]);

    await insertIfMissing(tx, 'vacancy_stages', [
        { id: 'vs-201', vacancyId: 'vac-002', sortOrder: 0, isBaseStage: true, name: 'Postulación en plataforma' },
        { id: 'vs-202', vacancyId: 'vac-002', sortOrder: 1, isBaseStage: true, name: 'Revisión de CV y Récord de Notas' },
        { id: 'vs-203', vacancyId: 'vac-002', sortOrder: 2, isBaseStage: false, name: 'Entrevista psicológica y técnica.' },
        { id: 'vs-204', vacancyId: 'vac-002', sortOrder: 3, isBaseStage: false, name: 'Examen médico ocupacional para trabajo en altura.' },
      ]);

    await insertIfMissing(tx, 'vacancy_required_documents', [
        { id: 'doc-201', vacancyId: 'vac-002', name: 'Currículum Vitae (CV) actualizado', isMandatory: true, sortOrder: 0 },
        { id: 'doc-202', vacancyId: 'vac-002', name: 'Certificados / Récord académico', isMandatory: true, sortOrder: 1 },
      ]);

    await insertIfMissing(tx, 'measurement_requirements', [
        { id: 'req-201', vacancyId: 'vac-002', skillName: 'MS Project / Primavera P6', category: 'herramienta', description: 'Planificación de ruta crítica y control presupuestario.', minScoreExpected: 4, isMandatory: true, sortOrder: 0 },
        { id: 'req-202', vacancyId: 'vac-002', skillName: 'Autocad y Lectura de Planos', category: 'tecnica', description: 'Revisión técnica de interferencias en obras civiles.', minScoreExpected: 4, isMandatory: true, sortOrder: 1 },
        { id: 'req-203', vacancyId: 'vac-002', skillName: 'Gestión de Valor Ganado (EVM)', category: 'tecnica', description: 'Métricas de costo y tiempo para proyectos de gran escala.', minScoreExpected: 3, isMandatory: false, sortOrder: 2 },
      ]);

  });
}

/**
 * Carga los datos de ejemplo solo la PRIMERA vez (base recién creada).
 * Si después RR. HH. borra esas convocatorias, no vuelven a aparecer.
 */
export async function seedOnce(): Promise<void> {
  const done = await queryOne(
    "SELECT TOP 1 name FROM dbo.schema_migrations WHERE name = N'seed:datos-ejemplo'"
  );
  if (done) return;
  const hasData = await queryOne('SELECT TOP 1 id FROM dbo.vacancies');
  if (!hasData) {
    await runSeed();
    console.log('[db] Datos de ejemplo cargados.');
  }
  await execute("INSERT INTO dbo.schema_migrations (name) VALUES (N'seed:datos-ejemplo')");
}

// npm run db:seed  ->  tsx backend/db/seed.ts
const isDirectEntry =
  Boolean(process.argv[1]) &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));

if (isDirectEntry) {
  (async () => {
    console.log('Iniciando seed idempotente en SQL Server...');
    await runMigrations();
    await runSeed();
    console.log('Seed completado correctamente.');
  })()
    .catch((err) => {
      console.error('Error ejecutando seed:', err);
      process.exitCode = 1;
    })
    .finally(async () => {
      await closePool();
    });
}
