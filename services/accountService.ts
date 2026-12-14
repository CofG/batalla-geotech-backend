import { AppError, handleDbError } from '../errors.ts';
import type { AuthenticatedUser } from '../middlewares/auth.ts';
import { authRepository } from '../repositories/authRepository.ts';
import { recruitmentRepository } from '../repositories/recruitmentRepository.ts';
import { hashPassword, verifyPassword } from '../utils/password.ts';
import { getCandidateProfile, validateNewPassword } from './authService.ts';

/**
 * Funciones de la cuenta del propio usuario:
 * - cambiar contraseña estando logueado
 * - cerrar sesión en todos los dispositivos
 * - descargar mis datos / eliminar mi cuenta (derechos ARCO, Ley 29733 Perú)
 */

export async function changeOwnPassword(
  user: AuthenticatedUser,
  input: { currentPassword?: string; newPassword?: string }
): Promise<AuthenticatedUser> {
  const currentPassword = input.currentPassword || '';
  const newPassword = input.newPassword || '';

  try {
    const row = await authRepository.findUserById(user.id);
    if (!row) throw new AppError(404, 'Usuario no encontrado.');
    if (!row.passwordHash) {
      throw new AppError(400, 'Tu cuenta usa Google para iniciar sesión y no tiene contraseña.');
    }
    if (!verifyPassword(currentPassword, row.passwordHash)) {
      throw new AppError(401, 'La contraseña actual es incorrecta.');
    }
    if (currentPassword === newPassword) {
      throw new AppError(400, 'La nueva contraseña debe ser distinta a la actual.');
    }
    validateNewPassword(newPassword, 'La nueva contraseña');

    const updated = await authRepository.updatePasswordAndBumpVersion(
      user.id,
      hashPassword(newPassword)
    );
    return {
      ...user,
      tokenVersion: updated.tokenVersion ?? 0,
    };
  } catch (err) {
    handleDbError('changeOwnPassword', err, 'No se pudo cambiar la contraseña.');
  }
}

export async function logoutEverywhere(user: AuthenticatedUser): Promise<void> {
  try {
    await authRepository.bumpTokenVersion(user.id);
  } catch (err) {
    handleDbError('logoutEverywhere', err, 'No se pudo cerrar la sesión.');
  }
}

export async function exportOwnData(user: AuthenticatedUser) {
  try {
    const profile = await getCandidateProfile(user.id);
    const appRows = await recruitmentRepository.findApplicationRows({
      staff: false,
      userId: user.id,
    });
    const applications = await recruitmentRepository.hydrateApplications(appRows);
    return {
      exportedAt: new Date().toISOString(),
      account: {
        id: user.id,
        email: user.email,
        fullName: user.fullName,
        role: user.role,
        authProvider: user.authProvider,
        createdAt: user.createdAt,
      },
      profile,
      applications: applications.map((a) => ({
        id: a.id,
        vacancyId: a.vacancyId,
        status: a.status,
        submittedAt: a.submittedAt,
        matchScorePercentage: a.matchScorePercentage,
        selfAssessment: a.answers,
        documents: (a.candidateProfile.uploadedDocuments || []).map((d) => ({
          documentName: d.documentName,
          fileName: d.fileName,
          status: d.status,
        })),
        exams: (a.examSubmissions || []).map((s) => ({
          examTitle: s.examTitle,
          totalScore: s.totalScore,
          maxScore: s.maxScore,
        })),
      })),
    };
  } catch (err) {
    handleDbError('exportOwnData', err, 'No se pudieron exportar tus datos.');
  }
}

export async function deleteOwnAccount(
  user: AuthenticatedUser,
  input: { password?: string; confirmation?: string }
): Promise<void> {
  if (user.role !== 'candidate') {
    throw new AppError(
      403,
      'Las cuentas de Empresa / TI no se eliminan desde aquí. Pide a un administrador que la desactive.'
    );
  }

  try {
    const row = await authRepository.findUserById(user.id);
    if (!row) throw new AppError(404, 'Usuario no encontrado.');

    if (row.passwordHash) {
      if (!verifyPassword(input.password || '', row.passwordHash)) {
        throw new AppError(401, 'La contraseña es incorrecta.');
      }
    } else if ((input.confirmation || '').trim().toUpperCase() !== 'ELIMINAR') {
      throw new AppError(400, 'Escribe ELIMINAR para confirmar la eliminación de tu cuenta.');
    }

    await authRepository.deleteUserById(user.id);
  } catch (err) {
    handleDbError('deleteOwnAccount', err, 'No se pudo eliminar la cuenta.');
  }
}
