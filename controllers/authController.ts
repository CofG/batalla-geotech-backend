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
      return respondWithSession(res, user, 201);
    } catch (err) {
      return sendHttpError(res, 'authController', err);
    }
  },

  logout(_req: Request, res: Response) {
    clearSessionCookie(res);
    return res.json({ ok: true });
  },

  async forgotPassword(req: Request, res: Response) {
    try {
      const originHeader =
        typeof req.headers.origin === 'string' ? req.headers.origin : undefined;
      const result = await requestPasswordReset(req.body?.email || '', originHeader);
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
