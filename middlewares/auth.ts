import type { Request, Response, NextFunction } from 'express';
import { adminAuth } from '../config/firebaseAdmin.ts';
import { SESSION_COOKIE_NAME, verifySessionToken } from '../utils/password.ts';
import { authRepository, type UserRow } from '../repositories/authRepository.ts';

export type AuthRole = 'candidate' | 'company' | 'admin';

export interface AuthenticatedUser {
  id: string;
  uid: string | null;
  email: string;
  fullName: string;
  role: AuthRole;
  status: 'active' | 'inactive';
  authProvider: 'local' | 'google';
  avatarUrl: string | null;
  tokenVersion: number;
  createdAt: string;
}

declare global {
  namespace Express {
    interface Request {
      authUser?: AuthenticatedUser;
      authViaCookie?: boolean;
    }
  }
}

function parseCookies(cookieHeader: string | undefined): Record<string, string> {
  if (!cookieHeader) return {};
  const result: Record<string, string> = {};
  for (const part of cookieHeader.split(';')) {
    const idx = part.indexOf('=');
    if (idx === -1) continue;
    const key = part.slice(0, idx).trim();
    const val = decodeURIComponent(part.slice(idx + 1).trim());
    if (key) result[key] = val;
  }
  return result;
}

function mapUserRow(row: UserRow): AuthenticatedUser {
  return {
    id: row.id,
    uid: row.uid,
    email: row.email,
    fullName: row.fullName,
    role: row.role === 'admin' || row.role === 'company' ? row.role : 'candidate',
    status: row.status === 'inactive' ? 'inactive' : 'active',
    authProvider: row.authProvider === 'google' ? 'google' : 'local',
    avatarUrl: row.avatarUrl,
    tokenVersion: row.tokenVersion ?? 0,
    createdAt: row.createdAt.toISOString(),
  };
}

function extractBearerToken(req: Request): string | null {
  const authHeader = req.headers.authorization;
  if (!authHeader || !authHeader.startsWith('Bearer ')) return null;
  const token = authHeader.slice(7).trim();
  return token || null;
}

async function resolveUserFromToken(token: string): Promise<AuthenticatedUser | null> {
  // 1. Check custom HMAC session token (2 dot-separated segments)
  if (token.split('.').length === 2) {
    const payload = verifySessionToken(token);
    if (!payload) return null;
    const row = await authRepository.findUserById(payload.userId);
    if (!row || row.status === 'inactive') return null;
    if ((payload.tokenVersion ?? 0) !== (row.tokenVersion ?? 0)) {
      return null;
    }
    return mapUserRow(row);
  }

  // 2. Otherwise verify Firebase ID token (3 dot-separated JWT segments)
  if (token.split('.').length === 3) {
    try {
      const decoded = await adminAuth.verifyIdToken(token);
      if (!decoded.uid) return null;
      const row = await authRepository.findUserByUid(decoded.uid);
      if (!row || row.status === 'inactive') return null;
      return mapUserRow(row);
    } catch {
      return null;
    }
  }

  return null;
}

export async function optionalAuth(req: Request, _res: Response, next: NextFunction) {
  try {
    const bearer = extractBearerToken(req);
    if (bearer) {
      const user = await resolveUserFromToken(bearer);
      if (user) {
        req.authUser = user;
        req.authViaCookie = false;
      }
      return next();
    }

    const cookies = parseCookies(req.headers.cookie);
    const cookieToken = cookies[SESSION_COOKIE_NAME];
    if (cookieToken) {
      const user = await resolveUserFromToken(cookieToken);
      if (user) {
        req.authUser = user;
        req.authViaCookie = true;
      }
    }
  } catch (err) {
    console.error('[auth] Failed to resolve session:', err);
  }
  return next();
}

export async function requireAuth(req: Request, res: Response, next: NextFunction) {
  await optionalAuth(req, res, () => {
    if (!req.authUser) {
      return res.status(401).json({ error: 'Debes iniciar sesión para continuar.' });
    }
    return next();
  });
}

export async function requireStaff(req: Request, res: Response, next: NextFunction) {
  await requireAuth(req, res, () => {
    const role = req.authUser?.role;
    if (role !== 'company' && role !== 'admin') {
      return res.status(403).json({
        error: 'No tienes permisos para acceder a este recurso de Empresa / TI.',
      });
    }
    return next();
  });
}

/** Solo administradores (rol "admin"). Las cuentas "company" no pueden pasar. */
export async function requireAdmin(req: Request, res: Response, next: NextFunction) {
  await requireAuth(req, res, () => {
    if (req.authUser?.role !== 'admin') {
      return res.status(403).json({
        error: 'Solo un administrador puede realizar esta acción.',
      });
    }
    return next();
  });
}

export function enforceCsrfForCookies(req: Request, res: Response, next: NextFunction) {
  const method = req.method.toUpperCase();
  if (method === 'GET' || method === 'HEAD' || method === 'OPTIONS') {
    return next();
  }
  // Requests using Authorization Bearer header are immune to CSRF
  if (req.headers.authorization?.startsWith('Bearer ')) {
    return next();
  }
  const hasCookie = Boolean(req.headers.cookie?.includes(`${SESSION_COOKIE_NAME}=`));
  if (!hasCookie) {
    return next();
  }
  const xRequestedWith = req.headers['x-requested-with'];
  if (xRequestedWith === 'fetch' || xRequestedWith === 'XMLHttpRequest') {
    return next();
  }
  return res.status(403).json({ error: 'Solicitud rechazada por verificación de origen.' });
}
