import { Router } from 'express';
import { usersController } from '../controllers/usersController.ts';
import { enforceCsrfForCookies, requireAdmin, requireStaff } from '../middlewares/auth.ts';

export const usersRouter = Router();

usersRouter.use('/users', enforceCsrfForCookies);

// Ver la lista: cualquier cuenta de Empresa / TI.
usersRouter.get('/users', requireStaff, usersController.list);
// Activar/desactivar cuentas y cambiar roles: SOLO administradores.
usersRouter.patch('/users/:id/status', requireAdmin, usersController.updateStatus);
usersRouter.patch('/users/:id/role', requireAdmin, usersController.updateRole);
