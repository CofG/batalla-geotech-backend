import crypto from 'node:crypto';
import { adminAuth } from '../config/firebaseAdmin.ts';
import {
  generateResetToken,
  hashPassword,
  hashResetToken,
  verifyPassword,
} from '../utils/password.ts';
import { AppError, handleDbError } from '../errors.ts';
import { validateAdultBirthDate } from '../validators/ageValidation.ts';
import { isCandidateProfileComplete } from '../validators/profileValidation.ts';
import type { CandidateProfile, CandidateProfileInput } from '../types/recruitment.ts';
import type { AuthenticatedUser, AuthRole } from '../middlewares/auth.ts';
import {
  authRepository,
  type CandidateProfileRow,
  type UserRow,
} from '../repositories/authRepository.ts';

import { sendPasswordResetEmail } from './emailService.ts';

/** Largo mínimo de contraseña para cuentas nuevas y cambios de contraseña. */
export const MIN_PASSWORD_LENGTH = 8;
const MAX_PASSWORD_LENGTH = 128;

/** Valida una contraseña nueva (registro, recuperación o cambio). */
export function validateNewPassword(password: string, label = 'La contraseña'): void {
  if (password.length < MIN_PASSWORD_LENGTH) {
    throw new AppError(400, `${label} debe tener al menos ${MIN_PASSWORD_LENGTH} caracteres.`);
  }
  if (password.length > MAX_PASSWORD_LENGTH) {
    throw new AppError(400, `${label} no puede superar ${MAX_PASSWORD_LENGTH} caracteres.`);
  }
  if (!/[A-Za-zÁÉÍÓÚáéíóúÑñ]/.test(password) || !/\d/.test(password)) {
    throw new AppError(400, `${label} debe incluir al menos una letra y un número.`);
  }
}

/** Comparación de textos en tiempo constante (evita ataques por tiempo de respuesta). */
function safeEqual(a: string, b: string): boolean {
  const ha = crypto.createHash('sha256').update(a).digest();
  const hb = crypto.createHash('sha256').update(b).digest();
  return crypto.timingSafeEqual(ha, hb);
}

/** URL pública de la app. Nunca se toma de cabeceras del navegador (evita enlaces falsificados). */
function getPublicAppUrl(): string {
  const appUrl = process.env['APP_URL']?.trim().replace(/\/$/, '');
  if (appUrl && /^https?:\/\//.test(appUrl)) return appUrl;
  return `http://localhost:${process.env['PORT'] || 3000}`;
}

const ACCOUNT_DISABLED_MESSAGE =
  'Tu cuenta está deshabilitada. Contacta al área de RR. HH. / administración de Batalla Geotech.';
const RESET_TOKEN_TTL_MS = 30 * 60 * 1000;
const GENERIC_FORGOT_MESSAGE =
  'Si el correo electrónico está registrado con contraseña, enviamos instrucciones para restablecerla. El enlace o código expira en 30 minutos.';

function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

function splitFullName(fullName: string): { firstName: string; lastName: string } {
  const clean = fullName.trim().replace(/\s+/g, ' ');
  if (!clean) return { firstName: '', lastName: '' };
  const parts = clean.split(' ');
  return {
    firstName: parts[0] || '',
    lastName: parts.slice(1).join(' '),
  };
}

function mapUser(row: UserRow): AuthenticatedUser {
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

function mapProfile(row: CandidateProfileRow): CandidateProfile {
  return {
    id: row.id,
    userId: row.userId,
    firstName: row.firstName,
    lastName: row.lastName,
    email: row.email,
    phone: row.phone,
    gender: (row.gender as CandidateProfile['gender']) || 'Preferir no decir',
    birthDate: row.birthDate,
    cityResidence: row.cityResidence,
    disabilityDeclaration:
      (row.disabilityDeclaration as CandidateProfile['disabilityDeclaration']) ||
      'Sin discapacidad',
    disabilityDetails: row.disabilityDetails || undefined,
    isComplete: row.isComplete,
  };
}

function extractRawToken(input: string): string {
  const trimmed = (input || '').trim();
  if (!trimmed) return '';
  try {
    if (trimmed.includes('resetToken=')) {
      const url = trimmed.startsWith('http')
        ? new URL(trimmed)
        : new URL(trimmed, 'http://localhost');
      return (url.searchParams.get('resetToken') || '').trim();
    }
  } catch {
    // Fall through to raw token value
  }
  return trimmed;
}

export const isProfileComplete = isCandidateProfileComplete;

export function hasEnvAdminConfigured(): boolean {
  const email = process.env['ADMIN_EMAIL']?.trim();
  const password = process.env['ADMIN_PASSWORD']?.trim();
  return Boolean(email && password);
}

export async function hasStaffAccount(): Promise<boolean> {
  if (hasEnvAdminConfigured()) return true;
  try {
    return await authRepository.hasAnyStaffUser();
  } catch (err) {
    handleDbError('hasStaffAccount', err, 'No se pudo consultar la configuración de cuentas.');
  }
}

export async function registerCandidate(input: {
  email: string;
  password: string;
  fullName?: string;
}): Promise<AuthenticatedUser> {
  const email = normalizeEmail(input.email || '');
  const password = input.password || '';
  const rawName = (input.fullName || '').trim();

  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new AppError(400, 'Ingresa un correo electrónico válido.');
  }
  if (email.length > 254) {
    throw new AppError(400, 'El correo electrónico es demasiado largo.');
  }
  validateNewPassword(password);

  try {
    const existing = await authRepository.findUserByEmail(email);
    if (existing) {
      throw new AppError(409, 'Este correo ya está registrado. Inicia sesión con tu cuenta.');
    }

    const userId = crypto.randomUUID();
    const displayName = (rawName || email.split('@')[0]).slice(0, 120);
    const passwordHash = hashPassword(password);
    const { firstName, lastName } = splitFullName(rawName);

    const createdUser = await authRepository.createCandidateWithProfile(
      {
        id: userId,
        email,
        passwordHash,
        fullName: displayName,
        role: 'candidate',
        status: 'active',
        authProvider: 'local',
      },
      {
        id: crypto.randomUUID(),
        userId,
        firstName,
        lastName,
        email,
        phone: '',
        gender: 'Preferir no decir',
        birthDate: '',
        cityResidence: '',
        disabilityDeclaration: 'Sin discapacidad',
        disabilityDetails: null,
        isComplete: false,
      }
    );

    return mapUser(createdUser);
  } catch (err) {
    handleDbError('registerCandidate', err, 'No se pudo completar el registro de la cuenta.');
  }
}

export async function loginWithPassword(input: {
  email: string;
  password: string;
}): Promise<AuthenticatedUser> {
  const email = normalizeEmail(input.email || '');
  const password = input.password || '';

  if (!email || !password) {
    throw new AppError(400, 'Ingresa tu correo electrónico y contraseña.');
  }

  try {
    const envAdminEmail = process.env['ADMIN_EMAIL']?.trim().toLowerCase();
    const envAdminPassword = process.env['ADMIN_PASSWORD']?.trim();

    if (
      envAdminEmail &&
      envAdminPassword &&
      email === envAdminEmail &&
      safeEqual(password, envAdminPassword)
    ) {
      const existingAdmin = await authRepository.findUserByEmail(envAdminEmail);
      if (existingAdmin) {
        if (existingAdmin.status === 'inactive') {
          throw new AppError(403, ACCOUNT_DISABLED_MESSAGE);
        }
        if (existingAdmin.role !== 'admin') {
          const updated = await authRepository.updateUser(existingAdmin.id, {
            role: 'admin',
            updatedAt: new Date(),
          });
          return mapUser(updated);
        }
        return mapUser(existingAdmin);
      }

      const companyName = process.env['VITE_COMPANY_NAME']?.trim() || 'BATALLA GEOTECH';
      const createdAdmin = await authRepository.createUser({
        id: crypto.randomUUID(),
        email: envAdminEmail,
        passwordHash: hashPassword(envAdminPassword),
        fullName: `Administrador (${companyName})`,
        role: 'admin',
        status: 'active',
        authProvider: 'local',
      });
      return mapUser(createdAdmin);
    }

    const userRow = await authRepository.findUserByEmail(email);
    if (!userRow) {
      throw new AppError(401, 'Credenciales inválidas. Verifica tu correo y contraseña.');
    }

    if (!userRow.passwordHash) {
      throw new AppError(
        401,
        'Esta cuenta usa inicio de sesión con Google. Utiliza el botón de Google.'
      );
    }

    if (!verifyPassword(password, userRow.passwordHash)) {
      throw new AppError(401, 'Credenciales inválidas. Verifica tu correo y contraseña.');
    }

    if (userRow.status === 'inactive') {
      throw new AppError(403, ACCOUNT_DISABLED_MESSAGE);
    }

    return mapUser(userRow);
  } catch (err) {
    handleDbError('loginWithPassword', err, 'Error al iniciar sesión.');
  }
}

export async function loginWithFirebaseIdToken(idToken: string): Promise<AuthenticatedUser> {
  if (!idToken || typeof idToken !== 'string') {
    throw new AppError(400, 'Token de autenticación no proporcionado.');
  }

  let decoded;
  try {
    decoded = await adminAuth.verifyIdToken(idToken);
  } catch {
    throw new AppError(401, 'La sesión de Google no es válida o expiró.');
  }

  if (!decoded.uid || !decoded.email) {
    throw new AppError(401, 'No se pudo obtener el correo verificado de Google.');
  }

  const email = normalizeEmail(decoded.email);
  const fullName = decoded.name?.trim() || email.split('@')[0];
  const avatarUrl = decoded.picture || null;
  const envAdminEmail = process.env['ADMIN_EMAIL']?.trim().toLowerCase();
  const isEnvAdmin = Boolean(envAdminEmail && email === envAdminEmail && decoded.email_verified);

  try {
    const existingByEmail = await authRepository.findUserByEmail(email);
    if (existingByEmail?.status === 'inactive') {
      throw new AppError(403, ACCOUNT_DISABLED_MESSAGE);
    }

    let userRow: UserRow;

    // Vincular Google a una cuenta existente solo si Google confirma que el correo es suyo.
    if (existingByEmail && existingByEmail.uid !== decoded.uid && !decoded.email_verified) {
      throw new AppError(
        403,
        'Tu correo de Google no está verificado. Inicia sesión con tu contraseña.'
      );
    }

    if (existingByEmail && existingByEmail.uid !== decoded.uid) {
      const targetRole: AuthRole = isEnvAdmin
        ? 'admin'
        : existingByEmail.role === 'admin' || existingByEmail.role === 'company'
          ? existingByEmail.role
          : 'candidate';

      userRow = await authRepository.updateUser(existingByEmail.id, {
        uid: decoded.uid,
        authProvider: 'google',
        avatarUrl: avatarUrl || existingByEmail.avatarUrl,
        role: targetRole,
        emailVerifiedAt: decoded.email_verified ? new Date() : existingByEmail.emailVerifiedAt,
        updatedAt: new Date(),
      });
    } else {
      userRow = await authRepository.upsertGoogleUserByUid(
        {
          id: existingByEmail?.id || crypto.randomUUID(),
          uid: decoded.uid,
          email,
          fullName,
          role: isEnvAdmin ? 'admin' : 'candidate',
          status: 'active',
          authProvider: 'google',
          avatarUrl,
          emailVerifiedAt: decoded.email_verified ? new Date() : null,
        },
        {
          email,
          fullName,
          avatarUrl,
          emailVerifiedAt: decoded.email_verified ? new Date() : null,
          updatedAt: new Date(),
        }
      );
    }

    if (userRow.role === 'candidate') {
      const { firstName, lastName } = splitFullName(userRow.fullName);
      await authRepository.ensureCandidateProfileExists({
        id: crypto.randomUUID(),
        userId: userRow.id,
        firstName,
        lastName,
        email: userRow.email,
        phone: '',
        gender: 'Preferir no decir',
        birthDate: '',
        cityResidence: '',
        disabilityDeclaration: 'Sin discapacidad',
        isComplete: false,
      });
    }

    return mapUser(userRow);
  } catch (err) {
    handleDbError('loginWithFirebaseIdToken', err, 'No se pudo validar tu cuenta con Google.');
  }
}

export async function setupInitialAdmin(input: {
  email: string;
  password: string;
  fullName?: string;
}): Promise<AuthenticatedUser> {
  const alreadyConfigured = await hasStaffAccount();
  if (alreadyConfigured) {
    throw new AppError(409, 'Ya existe una cuenta de Empresa / TI configurada.');
  }

  const email = normalizeEmail(input.email || '');
  const password = input.password || '';
  const companyName = process.env['VITE_COMPANY_NAME']?.trim() || 'BATALLA GEOTECH';
  const fullName = input.fullName?.trim() || `Equipo RR. HH. (${companyName})`;

  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new AppError(400, 'Ingresa un correo corporativo válido.');
  }
  validateNewPassword(password, 'La contraseña de administrador');

  try {
    const existing = await authRepository.findUserByEmail(email);
    if (existing) {
      throw new AppError(409, 'Ese correo ya está en uso.');
    }

    const created = await authRepository.createUser({
      id: crypto.randomUUID(),
      email,
      passwordHash: hashPassword(password),
      fullName,
      role: 'admin',
      status: 'active',
      authProvider: 'local',
    });

    return mapUser(created);
  } catch (err) {
    handleDbError('setupInitialAdmin', err, 'No se pudo configurar la cuenta administradora.');
  }
}

export async function getCandidateProfile(userId: string): Promise<CandidateProfile | null> {
  try {
    const row = await authRepository.findProfileByUserId(userId);
    return row ? mapProfile(row) : null;
  } catch (err) {
    handleDbError('getCandidateProfile', err, 'No se pudo cargar tu perfil.');
  }
}

export async function saveCandidateProfile(
  user: AuthenticatedUser,
  input: CandidateProfileInput
): Promise<CandidateProfile> {
  const firstName = (input.firstName || '').trim();
  const lastName = (input.lastName || '').trim();
  const phone = (input.phone || '').trim();
  const gender = input.gender || 'Preferir no decir';
  const birthDate = (input.birthDate || '').trim();
  const cityResidence = (input.cityResidence || '').trim();
  const disabilityDeclaration = input.disabilityDeclaration || 'Sin discapacidad';
  const disabilityDetails =
    disabilityDeclaration === 'Con discapacidad declarada'
      ? (input.disabilityDetails || '').trim() || null
      : null;

  const isComplete = Boolean(
    firstName &&
      lastName &&
      phone &&
      gender &&
      birthDate &&
      cityResidence &&
      disabilityDeclaration &&
      (disabilityDeclaration !== 'Con discapacidad declarada' || disabilityDetails)
  );

  if (!isComplete) {
    throw new AppError(
      400,
      disabilityDeclaration === 'Con discapacidad declarada' && !disabilityDetails
        ? 'Por favor especifica los detalles o ajustes razonables requeridos.'
        : 'Completa todos los campos obligatorios de tu perfil.'
    );
  }

  if (
    firstName.length > 80 ||
    lastName.length > 80 ||
    phone.length > 30 ||
    cityResidence.length > 120 ||
    birthDate.length > 10 ||
    (disabilityDetails?.length ?? 0) > 1000
  ) {
    throw new AppError(400, 'Uno de los campos del perfil supera el largo permitido.');
  }

  const ageError = validateAdultBirthDate(birthDate);
  if (ageError) {
    throw new AppError(400, ageError);
  }

  try {
    const fullName = `${firstName} ${lastName}`.trim();
    const saved = await authRepository.upsertProfileAndSyncUserName({
      profileInsert: {
        id: crypto.randomUUID(),
        userId: user.id,
        firstName,
        lastName,
        email: user.email,
        phone,
        gender,
        birthDate,
        cityResidence,
        disabilityDeclaration,
        disabilityDetails,
        isComplete: true,
        updatedAt: new Date(),
      },
      profileUpdate: {
        firstName,
        lastName,
        phone,
        gender,
        birthDate,
        cityResidence,
        disabilityDeclaration,
        disabilityDetails,
        isComplete: true,
        updatedAt: new Date(),
      },
      userId: user.id,
      newFullName: fullName && fullName !== user.fullName ? fullName : undefined,
    });

    return mapProfile(saved);
  } catch (err) {
    handleDbError('saveCandidateProfile', err, 'No se pudo guardar tu perfil de candidato.');
  }
}

export async function requestPasswordReset(rawEmail: string): Promise<{ message: string }> {
  const email = normalizeEmail(rawEmail || '');
  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new AppError(400, 'Ingresa un correo electrónico válido.');
  }

  try {
    const userRow = await authRepository.findUserByEmail(email);
    if (!userRow || !userRow.passwordHash || userRow.status === 'inactive') {
      return { message: GENERIC_FORGOT_MESSAGE };
    }

    const rawToken = generateResetToken();
    const tokenHash = hashResetToken(rawToken);
    const expiresAt = new Date(Date.now() + RESET_TOKEN_TTL_MS);

    await authRepository.replaceResetTokenForUser({
      userId: userRow.id,
      tokenId: crypto.randomUUID(),
      tokenHash,
      expiresAt,
    });

    const resetUrl = `${getPublicAppUrl()}/?resetToken=${encodeURIComponent(rawToken)}`;

    // El código NUNCA se devuelve en la respuesta HTTP: solo viaja por correo.
    const sent = await sendPasswordResetEmail(userRow.email, resetUrl, rawToken);

    // Solo para pruebas locales sin correo: imprimir el enlace en la consola del servidor
    // si se activa explícitamente DEV_PRINT_RESET_TOKEN=true (nunca en producción).
    if (
      !sent &&
      process.env['NODE_ENV'] !== 'production' &&
      process.env['DEV_PRINT_RESET_TOKEN'] === 'true'
    ) {
      console.info(`[password-reset][solo-desarrollo] Enlace para ${email}: ${resetUrl}`);
    }

    return { message: GENERIC_FORGOT_MESSAGE };
  } catch (err) {
    handleDbError(
      'requestPasswordReset',
      err,
      'No se pudo procesar la solicitud de recuperación.'
    );
  }
}

export async function resetPasswordWithToken(input: {
  token: string;
  newPassword: string;
}): Promise<{ message: string }> {
  const rawToken = extractRawToken(input.token || '');
  const newPassword = input.newPassword || '';

  if (!rawToken) {
    throw new AppError(400, 'Ingresa el código o enlace de recuperación.');
  }
  validateNewPassword(newPassword, 'La nueva contraseña');

  try {
    const tokenHash = hashResetToken(rawToken);
    const tokenRow = await authRepository.findResetTokenByHash(tokenHash);

    if (!tokenRow || tokenRow.usedAt) {
      throw new AppError(
        400,
        'El enlace o código de recuperación no es válido o ya fue utilizado.'
      );
    }

    if (tokenRow.expiresAt.getTime() < Date.now()) {
      throw new AppError(
        400,
        'El enlace o código de recuperación ha expirado. Solicita uno nuevo.'
      );
    }

    await authRepository.applyPasswordReset(tokenRow.userId, hashPassword(newPassword));

    return {
      message:
        'Tu contraseña ha sido actualizada correctamente. Ya puedes iniciar sesión con tu nueva contraseña.',
    };
  } catch (err) {
    handleDbError('resetPasswordWithToken', err, 'No se pudo restablecer la contraseña.');
  }
}
