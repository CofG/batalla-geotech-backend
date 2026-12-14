import { Router } from 'express';
import { authController } from '../controllers/authController.ts';
import {
  enforceCsrfForCookies,
  optionalAuth,
  requireAuth,
} from '../middlewares/auth.ts';

export const authRouter = Router();

authRouter.get('/auth/config', authController.getConfig);
authRouter.post('/auth/register', authController.register);
authRouter.post('/auth/login', authController.login);
authRouter.post('/auth/firebase', authController.loginFirebase);
authRouter.post('/auth/setup-admin', authController.setupAdmin);
authRouter.post('/auth/logout', authController.logout);
authRouter.post('/auth/forgot-password', authController.forgotPassword);
authRouter.post('/auth/reset-password', authController.resetPassword);
authRouter.get('/auth/me', optionalAuth, authController.me);

authRouter.get('/profile', requireAuth, authController.getProfile);
authRouter.put('/profile', enforceCsrfForCookies, requireAuth, authController.saveProfile);
