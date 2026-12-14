import { Router } from 'express';
import { recruitmentController } from '../controllers/recruitmentController.ts';
import {
  enforceCsrfForCookies,
  optionalAuth,
  requireAuth,
  requireStaff,
} from '../middlewares/auth.ts';

export const recruitmentRouter = Router();

recruitmentRouter.use(enforceCsrfForCookies);

// Vacancies
recruitmentRouter.get('/vacancies', optionalAuth, recruitmentController.listVacancies);
recruitmentRouter.get('/vacancies/:id', optionalAuth, recruitmentController.getVacancyById);
recruitmentRouter.post('/vacancies', requireStaff, recruitmentController.createVacancy);
recruitmentRouter.put('/vacancies/:id', requireStaff, recruitmentController.updateVacancy);
recruitmentRouter.patch(
  '/vacancies/:id/status',
  requireStaff,
  recruitmentController.updateVacancyStatus
);
recruitmentRouter.delete('/vacancies/:id', requireStaff, recruitmentController.deleteVacancy);

// Templates
recruitmentRouter.get('/templates', requireStaff, recruitmentController.listTemplates);
recruitmentRouter.post('/templates', requireStaff, recruitmentController.createTemplate);
recruitmentRouter.put('/templates/:id', requireStaff, recruitmentController.updateTemplate);
recruitmentRouter.delete('/templates/:id', requireStaff, recruitmentController.deleteTemplate);

// Applications
recruitmentRouter.get('/applications', requireAuth, recruitmentController.listApplications);
recruitmentRouter.post('/applications', requireAuth, recruitmentController.createApplication);
recruitmentRouter.patch(
  '/applications/:id/stage-status',
  requireStaff,
  recruitmentController.updateApplicationStageStatus
);
recruitmentRouter.delete('/applications/:id', requireAuth, recruitmentController.deleteApplication);

// Documents
recruitmentRouter.patch(
  '/applications/:id/documents/:docId/review',
  requireStaff,
  recruitmentController.reviewDocument
);
recruitmentRouter.post(
  '/applications/:id/documents/:docId/resubmit',
  requireAuth,
  recruitmentController.resubmitDocument
);
recruitmentRouter.get(
  '/applications/:id/documents/:docId/file',
  requireAuth,
  recruitmentController.getDocumentFile
);

// Exams & Submissions
recruitmentRouter.get(
  '/vacancies/:id/exams',
  optionalAuth,
  recruitmentController.getVacancyExams
);
recruitmentRouter.put(
  '/vacancies/:id/exams',
  requireStaff,
  recruitmentController.replaceVacancyExams
);
recruitmentRouter.post(
  '/applications/:id/exams/:examId/submit',
  requireAuth,
  recruitmentController.submitExam
);
recruitmentRouter.patch(
  '/submissions/:submissionId/grade',
  requireStaff,
  recruitmentController.gradeSubmission
);
