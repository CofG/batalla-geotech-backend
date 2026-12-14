import type { Request, Response } from 'express';
import {
  getCandidateProfile,
  hasStaffAccount,
  loginWithFirebaseIdToken,
  loginWithPassword,
  registerCandidate,
  requestPasswordReset,
  resetPasswordWithToken,
  saveCandidateProfile,
  setupInitialAdmin,
} from '../services/authService.ts';
import type { AuthenticatedUser } from '../middlewares/auth.ts';
import { SESSION_COOKIE_NAME, signSessionToken } from '../utils/password.ts';
import { sendHttpError } from '../errors.ts';
import {
  changeOwnPassword,
  deleteOwnAccount,
  exportOwnData,
  logoutEverywhere,
} from '../services/accountService.ts';
import { recordAudit } from '../repositories/auditRepository.ts';

function setSessionCookie(res: Response, token: string) {
  res.cookie(SESSION_COOKIE_NAME, token, {
    httpOnly: true,
    secure: true,
    sameSite: 'none',
    partitioned: true,
    maxAge: 1000 * 60 * 60 * 24 * 7,
    path: '/',
  });
}

function clearSessionCookie(res: Response) {
  res.clearCookie(SESSION_COOKIE_NAME, {
    httpOnly: true,
    secure: true,
    sameSite: 'none',
    partitioned: true,
    path: '/',
  });
}

function respondWithSession(res: Response, user: AuthenticatedUser, status = 200) {
  const token = signSessionToken({
    userId: user.id,
    role: user.role,
    email: user.email,
    tokenVersion: user.tokenVersion ?? 0,
  });
  setSessionCookie(res, token);
  return res.status(status).json({ user, token });
}

export const authController = {
  async getConfig(_req: Request, res: Response) {
    try {
      const companyConfigured = await hasStaffAccount();
      return res.json({ companyConfigured });
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async register(req: Request, res: Response) {
    try {
      const user = await registerCandidate(req.body || {});
      return respondWithSession(res, user, 201);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async login(req: Request, res: Response) {
    try {
      const user = await loginWithPassword(req.body || {});
      return respondWithSession(res, user);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async loginFirebase(req: Request, res: Response) {
    try {
      const { idToken } = req.body || {};
      const user = await loginWithFirebaseIdToken(idToken);
      return respondWithSession(res, user);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async setupAdmin(req: Request, res: Response) {
    try {
      const user = await setupInitialAdmin(req.body || {});
      void recordAudit({
        actor: user,
        action: 'auth.initial_admin_created',
        entityType: 'user',
        entityId: user.id,
        ipAddress: req.ip,
      });
      return respondWithSession(res, user, 201);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async logout(req: Request, res: Response) {
    // Invalida el token en el servidor (antes solo se borraba la cookie y el token
    // seguía sirviendo hasta 7 días si alguien lo había copiado).
    if (req.authUser) {
      try {
        await logoutEverywhere(req.authUser);
      } catch (err) {
        console.error('[authController] logout:', err);
      }
    }
    clearSessionCookie(res);
    return res.json({ ok: true });
  },

  async changePassword(req: Request, res: Response) {
    try {
      const updatedUser = await changeOwnPassword(req.authUser!, req.body || {});
      void recordAudit({
        actor: req.authUser,
        action: 'auth.password_changed',
        entityType: 'user',
        entityId: req.authUser!.id,
        ipAddress: req.ip,
      });
      // Se emite una sesión nueva: las demás sesiones abiertas quedan cerradas.
      return respondWithSession(res, updatedUser);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async exportMyData(req: Request, res: Response) {
    try {
      const data = await exportOwnData(req.authUser!);
      res.setHeader('Content-Disposition', 'attachment; filename="mis-datos.json"');
      return res.json(data);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async deleteMyAccount(req: Request, res: Response) {
    try {
      const user = req.authUser!;
      await deleteOwnAccount(user, req.body || {});
      void recordAudit({
        actor: null,
        action: 'account.deleted_by_owner',
        entityType: 'user',
        entityId: user.id,
        details: { email: user.email },
        ipAddress: req.ip,
      });
      clearSessionCookie(res);
      return res.json({ ok: true });
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async forgotPassword(req: Request, res: Response) {
    try {
      const result = await requestPasswordReset(req.body?.email || '');
      return res.json(result);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async resetPassword(req: Request, res: Response) {
    try {
      const result = await resetPasswordWithToken({
        token: req.body?.token || '',
        newPassword: req.body?.newPassword || '',
      });
      clearSessionCookie(res);
      return res.json(result);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async me(req: Request, res: Response) {
    try {
      if (!req.authUser) {
        return res.json({ user: null, profile: null });
      }
      const profile =
        req.authUser.role === 'candidate'
          ? await getCandidateProfile(req.authUser.id)
          : null;
      return res.json({ user: req.authUser, profile });
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async getProfile(req: Request, res: Response) {
    try {
      const profile = await getCandidateProfile(req.authUser!.id);
      return res.json({ profile });
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  async saveProfile(req: Request, res: Response) {
    try {
      const profile = await saveCandidateProfile(req.authUser!, req.body || {});
      return res.json({ profile });
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },
};
