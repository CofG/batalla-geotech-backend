import { AppError, handleDbError } from '../errors.ts';
import type { AuthenticatedUser, AuthRole } from '../middlewares/auth.ts';
import type { AdminUserRecord, UserAccountStatus } from '../../shared/types/recruitment.ts';
import {
  usersRepository,
  type AdminUserQueryRow,
} from '../repositories/usersRepository.ts';

export interface ListUsersFilters {
  search?: string;
  role?: string;
  status?: string;
}

const VALID_ROLES: AuthRole[] = ['candidate', 'company', 'admin'];
const VALID_STATUSES: UserAccountStatus[] = ['active', 'inactive'];

function isStaffRole(role: string): boolean {
  return role === 'company' || role === 'admin';
}

function mapAdminUserRow(row: AdminUserQueryRow): AdminUserRecord {
  return {
    id: row.id,
    email: row.email,
    fullName: row.fullName,
    role: row.role === 'admin' || row.role === 'company' ? row.role : 'candidate',
    status: row.status === 'inactive' ? 'inactive' : 'active',
    authProvider: row.authProvider === 'google' ? 'google' : 'local',
    avatarUrl: row.avatarUrl || undefined,
    createdAt: row.createdAt.toISOString(),
    hasCompleteProfile: Boolean(row.hasCompleteProfile),
    applicationsCount: Number(row.applicationsCount || 0),
  };
}

export async function listUsers(filters: ListUsersFilters = {}): Promise<AdminUserRecord[]> {
  try {
    const search = (filters.search || '').trim() || undefined;
    const roleRaw = (filters.role || '').trim();
    const statusRaw = (filters.status || '').trim();

    const rows = await usersRepository.findAllWithStats({
      search,
      role: VALID_ROLES.includes(roleRaw as AuthRole) ? (roleRaw as AuthRole) : undefined,
      status: VALID_STATUSES.includes(statusRaw as UserAccountStatus)
        ? (statusRaw as UserAccountStatus)
        : undefined,
    });

    return rows.map(mapAdminUserRow);
  } catch (err) {
    handleDbError('listUsers', err, 'No se pudo obtener la lista de usuarios registrados.');
  }
}

export async function updateUserStatus(
  targetUserId: string,
  nextStatusRaw: unknown,
  actor: AuthenticatedUser
): Promise<AdminUserRecord> {
  const nextStatus = typeof nextStatusRaw === 'string' ? nextStatusRaw.trim() : '';
  if (!VALID_STATUSES.includes(nextStatus as UserAccountStatus)) {
    throw new AppError(400, 'Estado inválido. Usa "active" o "inactive".');
  }
  const status = nextStatus as UserAccountStatus;

  if (targetUserId === actor.id && status === 'inactive') {
    throw new AppError(400, 'No puedes deshabilitar tu propia cuenta activa.');
  }

  try {
    const target = await usersRepository.findBasicById(targetUserId);
    if (!target) {
      throw new AppError(404, 'Usuario no encontrado.');
    }

    const disablingActiveStaff =
      status === 'inactive' && isStaffRole(target.role) && target.status !== 'inactive';

    await usersRepository.updateStatusWithGuard({
      targetUserId: target.id,
      nextStatus: status,
      validateLastActiveStaff: async () => {
        if (disablingActiveStaff) {
          throw new AppError(
            400,
            'No puedes deshabilitar la última cuenta administrativa activa del sistema.'
          );
        }
      },
    });

    const updated = await usersRepository.findByIdWithStats(targetUserId);
    if (!updated) throw new AppError(404, 'Usuario no encontrado.');
    return mapAdminUserRow(updated);
  } catch (err) {
    handleDbError('updateUserStatus', err, 'No se pudo actualizar el estado del usuario.');
  }
}

export async function updateUserRole(
  targetUserId: string,
  nextRoleRaw: unknown,
  actor: AuthenticatedUser
): Promise<AdminUserRecord> {
  const nextRole = typeof nextRoleRaw === 'string' ? nextRoleRaw.trim() : '';
  if (!VALID_ROLES.includes(nextRole as AuthRole)) {
    throw new AppError(400, 'Rol inválido. Usa "candidate", "company" o "admin".');
  }
  const role = nextRole as AuthRole;

  if (targetUserId === actor.id && role === 'candidate') {
    throw new AppError(
      400,
      'No puedes quitar permisos administrativos a tu propia cuenta desde este panel.'
    );
  }

  try {
    const target = await usersRepository.findBasicById(targetUserId);
    if (!target) {
      throw new AppError(404, 'Usuario no encontrado.');
    }

    const demotingActiveStaff =
      isStaffRole(target.role) && !isStaffRole(role) && target.status !== 'inactive';
    const shouldBumpTokenVersion = target.role !== role && target.id !== actor.id;

    await usersRepository.updateRoleWithGuard({
      targetUserId: target.id,
      nextRole: role,
      bumpTokenVersion: shouldBumpTokenVersion,
      checkLastActiveStaff: demotingActiveStaff,
      onNoActiveStaffLeft: () => {
        throw new AppError(
          400,
          'No puedes cambiar el rol de la última cuenta administrativa activa del sistema.'
        );
      },
    });

    const updated = await usersRepository.findByIdWithStats(targetUserId);
    if (!updated) throw new AppError(404, 'Usuario no encontrado.');
    return mapAdminUserRow(updated);
  } catch (err) {
    handleDbError('updateUserRole', err, 'No se pudo actualizar el rol del usuario.');
  }
}
