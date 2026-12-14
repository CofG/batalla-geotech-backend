import { Router } from 'express';
import { usersController } from '../controllers/usersController.ts';
import { enforceCsrfForCookies, requireStaff } from '../middlewares/auth.ts';

export const usersRouter = Router();

usersRouter.use('/users', enforceCsrfForCookies, requireStaff);

usersRouter.get('/users', usersController.list);
usersRouter.patch('/users/:id/status', usersController.updateStatus);
usersRouter.patch('/users/:id/role', usersController.updateRole);
