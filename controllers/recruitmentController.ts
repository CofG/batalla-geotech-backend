import type { Request, Response } from 'express';
import { sendHttpError } from '../errors.ts';
import {
  createApplication,
  createTemplate,
  createVacancy,
  deleteApplication,
  deleteTemplate,
  deleteVacancy,
  getApplicationDocumentFile,
  getVacancyById,
  getVacancyExams,
  gradeSubmission,
  listApplications,
  listTemplates,
  listVacancies,
  replaceVacancyExams,
  resubmitApplicationDocument,
  reviewApplicationDocument,
  submitExam,
  updateApplicationStageOrStatus,
  updateTemplate,
  updateVacancy,
  updateVacancyStatus,
} from '../services/recruitmentService.ts';
import { buildSafeContentDisposition } from '../services/recruitmentRules.ts';

export const recruitmentController = {
  // ---------- Vacancies ----------
  async listVacancies(req: Request, res: Response) {
    try {
      const vacancies = await listVacancies(req.authUser);
      return res.json({ vacancies });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async getVacancyById(req: Request, res: Response) {
    try {
      const vacancy = await getVacancyById(req.params.id, req.authUser);
      return res.json({ vacancy });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async createVacancy(req: Request, res: Response) {
    try {
      const vacancy = await createVacancy(req.body || {}, req.authUser!);
      return res.status(201).json({ vacancy });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async updateVacancy(req: Request, res: Response) {
    try {
      const vacancy = await updateVacancy(req.params.id, req.body || {}, req.authUser!);
      return res.json({ vacancy });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async updateVacancyStatus(req: Request, res: Response) {
    try {
      const vacancy = await updateVacancyStatus(
        req.params.id,
        req.body?.status,
        req.authUser!
      );
      return res.json({ vacancy });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async deleteVacancy(req: Request, res: Response) {
    try {
      await deleteVacancy(req.params.id, req.authUser);
      return res.json({ ok: true });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  // ---------- Templates ----------
  async listTemplates(_req: Request, res: Response) {
    try {
      const templates = await listTemplates();
      return res.json({ templates });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async createTemplate(req: Request, res: Response) {
    try {
      const template = await createTemplate(req.body || {}, req.authUser!);
      return res.status(201).json({ template });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async updateTemplate(req: Request, res: Response) {
    try {
      const template = await updateTemplate(req.params.id, req.body || {});
      return res.json({ template });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async deleteTemplate(req: Request, res: Response) {
    try {
      await deleteTemplate(req.params.id);
      return res.json({ ok: true });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  // ---------- Applications ----------
  async listApplications(req: Request, res: Response) {
    try {
      const vacancyId =
        typeof req.query.vacancyId === 'string' ? req.query.vacancyId : undefined;
      // Paginación opcional: ?limit=50&offset=0 (sin parámetros = todo, como antes)
      const limitRaw = Number(req.query.limit);
      const offsetRaw = Number(req.query.offset);
      const pagination = {
        limit: Number.isFinite(limitRaw) && limitRaw > 0 ? Math.min(200, Math.floor(limitRaw)) : undefined,
        offset: Number.isFinite(offsetRaw) && offsetRaw > 0 ? Math.floor(offsetRaw) : undefined,
      };
      const applications = await listApplications(req.authUser!, vacancyId, pagination);
      return res.json({ applications });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async createApplication(req: Request, res: Response) {
    try {
      const application = await createApplication(req.authUser!, req.body || {});
      return res.status(201).json({ application });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async updateApplicationStageStatus(req: Request, res: Response) {
    try {
      const application = await updateApplicationStageOrStatus(
        req.params.id,
        req.body || {},
        req.authUser
      );
      return res.json({ application });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async deleteApplication(req: Request, res: Response) {
    try {
      await deleteApplication(req.params.id, req.authUser!);
      return res.json({ ok: true });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  // ---------- Documents ----------
  async reviewDocument(req: Request, res: Response) {
    try {
      const application = await reviewApplicationDocument(
        req.params.id,
        req.params.docId,
        req.authUser!,
        req.body || {}
      );
      return res.json({ application });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async resubmitDocument(req: Request, res: Response) {
    try {
      const application = await resubmitApplicationDocument(
        req.params.id,
        req.params.docId,
        req.authUser!,
        req.body || {}
      );
      return res.json({ application });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async getDocumentFile(req: Request, res: Response) {
    try {
      const file = await getApplicationDocumentFile(
        req.params.id,
        req.params.docId,
        req.authUser!
      );
      if (file.buffer) {
        const forceDownload = req.query.download === '1';
        const isInlineAllowed =
          !forceDownload &&
          (file.mimeType === 'application/pdf' || file.mimeType.startsWith('image/'));

        res.setHeader('Content-Type', file.mimeType);
        res.setHeader('X-Content-Type-Options', 'nosniff');
        res.setHeader(
          'Content-Disposition',
          buildSafeContentDisposition(file.fileName, isInlineAllowed)
        );
        // Documentos personales: que ningún proxy ni el navegador los guarde en caché.
        res.setHeader('Cache-Control', 'private, no-store');
        return res.send(file.buffer);
      }

      // Ya no se redirige a enlaces externos (riesgo de phishing).
      return res.status(404).json({ error: 'El archivo no tiene vista previa disponible.' });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  // ---------- Exams ----------
  async getVacancyExams(req: Request, res: Response) {
    try {
      const exams = await getVacancyExams(req.params.id, req.authUser);
      return res.json({ exams });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async replaceVacancyExams(req: Request, res: Response) {
    try {
      const exams = await replaceVacancyExams(
        req.params.id,
        Array.isArray(req.body?.exams) ? req.body.exams : [],
        req.body?.examAccessMode
      );
      return res.json({ exams });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async submitExam(req: Request, res: Response) {
    try {
      const submission = await submitExam(
        req.params.id,
        req.params.examId,
        req.authUser!,
        req.body || {}
      );
      return res.status(201).json({ submission });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },

  async gradeSubmission(req: Request, res: Response) {
    try {
      const scores =
        req.body?.scores && typeof req.body.scores === 'object' ? req.body.scores : {};
      const submission = await gradeSubmission(req.params.submissionId, scores, req.authUser);
      return res.json({ submission });
    } catch (err) {
      return sendHttpError(res, 'recruitmentController', err);
    }
  },
};
