import { execute, query, queryOne, withTransaction, type Tx } from '../db/index.ts';
import type { UserAccountStatus, UserRole } from '../types/recruitment.ts';

export interface AdminUserQueryRow {
  id: string;
  email: string;
  fullName: string;
  role: string;
  status: string;
  authProvider: string;
  avatarUrl: string | null;
  createdAt: Date;
  hasCompleteProfile: boolean | null;
  applicationsCount: number;
}

export interface ListUsersRepoFilters {
  search?: string;
  role?: UserRole;
  status?: UserAccountStatus;
}

const SELECT_WITH_STATS = `
  SELECT
    u.id,
    u.email,
    u.full_name       AS fullName,
    u.role,
    u.status,
    u.auth_provider   AS authProvider,
    u.avatar_url      AS avatarUrl,
    u.created_at      AS createdAt,
    cp.is_complete    AS hasCompleteProfile,
    COALESCE((SELECT COUNT(*) FROM dbo.job_applications ja WHERE ja.candidate_id = u.id), 0)
                      AS applicationsCount
  FROM dbo.users u
  LEFT JOIN dbo.candidate_profiles cp ON cp.user_id = u.id`;

async function countOtherActiveStaff(tx: Tx, targetUserId: string): Promise<number> {
  const row = await queryOne<{ total: number }>(
    `SELECT COUNT(*) AS total FROM dbo.users
     WHERE id <> @targetUserId AND status = N'active' AND role IN (N'company', N'admin')`,
    { targetUserId },
    tx
  );
  return Number(row?.total || 0);
}

export const usersRepository = {
  async findByIdWithStats(userId: string): Promise<AdminUserQueryRow | undefined> {
    return queryOne<AdminUserQueryRow>(`${SELECT_WITH_STATS} WHERE u.id = @userId`, { userId });
  },

  async findAllWithStats(filters: ListUsersRepoFilters = {}): Promise<AdminUserQueryRow[]> {
    const conditions: string[] = [];
    const params: Record<string, unknown> = {};

    if (filters.search) {
      // La intercalación por defecto de SQL Server ya no distingue mayúsculas (como ILIKE).
      conditions.push('(u.full_name LIKE @pattern OR u.email LIKE @pattern)');
      params.pattern = `%${filters.search.replace(/[[%_]/g, '[$&]')}%`;
    }
    if (filters.role) {
      conditions.push('u.role = @role');
      params.role = filters.role;
    }
    if (filters.status) {
      conditions.push('u.status = @status');
      params.status = filters.status;
    }

    const where = conditions.length ? ` WHERE ${conditions.join(' AND ')}` : '';
    return query<AdminUserQueryRow>(
      `${SELECT_WITH_STATS}${where} ORDER BY u.created_at DESC`,
      params
    );
  },

  async findBasicById(userId: string): Promise<{
    id: string;
    role: string;
    status: string;
  } | undefined> {
    return queryOne('SELECT TOP 1 id, role, status FROM dbo.users WHERE id = @userId', {
      userId,
    });
  },

  async updateStatusWithGuard(params: {
    targetUserId: string;
    nextStatus: UserAccountStatus;
    validateLastActiveStaff: () => Promise<void>;
  }): Promise<void> {
    await withTransaction(async (tx) => {
      if (params.nextStatus === 'inactive') {
        if ((await countOtherActiveStaff(tx, params.targetUserId)) < 1) {
          await params.validateLastActiveStaff();
        }
      }

      const bump = params.nextStatus === 'inactive' ? ', token_version = token_version + 1' : '';
      await execute(
        `UPDATE dbo.users SET status = @status, updated_at = @now${bump} WHERE id = @id`,
        { status: params.nextStatus, now: new Date(), id: params.targetUserId },
        tx
      );
    });
  },

  async updateRoleWithGuard(params: {
    targetUserId: string;
    nextRole: UserRole;
    bumpTokenVersion: boolean;
    checkLastActiveStaff: boolean;
    onNoActiveStaffLeft: () => never;
  }): Promise<void> {
    await withTransaction(async (tx) => {
      if (params.checkLastActiveStaff) {
        if ((await countOtherActiveStaff(tx, params.targetUserId)) < 1) {
          params.onNoActiveStaffLeft();
        }
      }

      const bump = params.bumpTokenVersion ? ', token_version = token_version + 1' : '';
      await execute(
        `UPDATE dbo.users SET role = @role, updated_at = @now${bump} WHERE id = @id`,
        { role: params.nextRole, now: new Date(), id: params.targetUserId },
        tx
      );
    });
  },
};
