import { Router } from 'express';
import { authController } from '../controllers/authController.ts';
import {
  enforceCsrfForCookies,
  optionalAuth,
  requireAuth,
} from '../middlewares/auth.ts';
import {
  forgotPasswordLimiter,
  loginLimiter,
  registerLimiter,
  resetPasswordLimiter,
} from '../middlewares/security.ts';

export const authRouter = Router();

authRouter.get('/auth/config', authController.getConfig);
authRouter.post('/auth/register', registerLimiter, authController.register);
authRouter.post('/auth/login', loginLimiter, authController.login);
authRouter.post('/auth/firebase', loginLimiter, authController.loginFirebase);
authRouter.post('/auth/setup-admin', registerLimiter, authController.setupAdmin);
authRouter.post('/auth/logout', enforceCsrfForCookies, optionalAuth, authController.logout);
authRouter.post('/auth/forgot-password', forgotPasswordLimiter, authController.forgotPassword);
authRouter.post('/auth/reset-password', resetPasswordLimiter, authController.resetPassword);
authRouter.get('/auth/me', optionalAuth, authController.me);

// Cuenta propia (nuevos)
authRouter.post(
  '/auth/change-password',
  resetPasswordLimiter,
  enforceCsrfForCookies,
  requireAuth,
  authController.changePassword
);
authRouter.get('/account/export', requireAuth, authController.exportMyData);
authRouter.delete(
  '/account',
  resetPasswordLimiter,
  enforceCsrfForCookies,
  requireAuth,
  authController.deleteMyAccount
);

authRouter.get('/profile', requireAuth, authController.getProfile);
authRouter.put('/profile', enforceCsrfForCookies, requireAuth, authController.saveProfile);
