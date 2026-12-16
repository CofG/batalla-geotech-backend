import { and, desc, eq, ilike, inArray, ne, or, sql } from 'drizzle-orm';
import { db } from '../db/index.ts';
import { candidateProfiles, jobApplications, users } from '../db/schema.ts';
import type { UserAccountStatus, UserRole } from '../../shared/types/recruitment.ts';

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

export const usersRepository = {
  async findByIdWithStats(userId: string): Promise<AdminUserQueryRow | undefined> {
    const [row] = await db
      .select({
        id: users.id,
        email: users.email,
        fullName: users.fullName,
        role: users.role,
        status: users.status,
        authProvider: users.authProvider,
        avatarUrl: users.avatarUrl,
        createdAt: users.createdAt,
        hasCompleteProfile: candidateProfiles.isComplete,
        applicationsCount: sql<number>`COALESCE((
          SELECT COUNT(*)::int
          FROM job_applications ja
          WHERE ja.candidate_id = ${users.id}
        ), 0)`,
      })
      .from(users)
      .leftJoin(candidateProfiles, eq(candidateProfiles.userId, users.id))
      .where(eq(users.id, userId))
      .limit(1);

    return row;
  },

  async findAllWithStats(filters: ListUsersRepoFilters = {}): Promise<AdminUserQueryRow[]> {
    const conditions = [];

    if (filters.search) {
      const pattern = `%${filters.search}%`;
      conditions.push(or(ilike(users.fullName, pattern), ilike(users.email, pattern)));
    }

    if (filters.role) {
      conditions.push(eq(users.role, filters.role));
    }

    if (filters.status) {
      conditions.push(eq(users.status, filters.status));
    }

    const appCountsSubquery = db
      .select({
        candidateId: jobApplications.candidateId,
        count: sql<number>`COUNT(*)::int`.as('app_count'),
      })
      .from(jobApplications)
      .groupBy(jobApplications.candidateId)
      .as('app_counts');

    return db
      .select({
        id: users.id,
        email: users.email,
        fullName: users.fullName,
        role: users.role,
        status: users.status,
        authProvider: users.authProvider,
        avatarUrl: users.avatarUrl,
        createdAt: users.createdAt,
        hasCompleteProfile: candidateProfiles.isComplete,
        applicationsCount: sql<number>`COALESCE(${appCountsSubquery.count}, 0)`,
      })
      .from(users)
      .leftJoin(candidateProfiles, eq(candidateProfiles.userId, users.id))
      .leftJoin(appCountsSubquery, eq(appCountsSubquery.candidateId, users.id))
      .where(conditions.length > 0 ? and(...conditions) : undefined)
      .orderBy(desc(users.createdAt));
  },

  async findBasicById(userId: string): Promise<{
    id: string;
    role: string;
    status: string;
  } | undefined> {
    const [row] = await db
      .select({
        id: users.id,
        role: users.role,
        status: users.status,
      })
      .from(users)
      .where(eq(users.id, userId))
      .limit(1);
    return row;
  },

  async updateStatusWithGuard(params: {
    targetUserId: string;
    nextStatus: UserAccountStatus;
    validateLastActiveStaff: () => Promise<void>;
  }): Promise<void> {
    await db.transaction(async (tx) => {
      if (params.nextStatus === 'inactive') {
        const [{ activeStaffCount }] = await tx
          .select({
            activeStaffCount: sql<number>`COUNT(*)::int`,
          })
          .from(users)
          .where(
            and(
              ne(users.id, params.targetUserId),
              eq(users.status, 'active'),
              inArray(users.role, ['company', 'admin'])
            )
          );
        if (Number(activeStaffCount || 0) < 1) {
          await params.validateLastActiveStaff();
        }
      }

      const updateFields =
        params.nextStatus === 'inactive'
          ? {
              status: params.nextStatus,
              tokenVersion: sql`${users.tokenVersion} + 1`,
              updatedAt: new Date(),
            }
          : {
              status: params.nextStatus,
              updatedAt: new Date(),
            };

      await tx.update(users).set(updateFields).where(eq(users.id, params.targetUserId));
    });
  },

  async updateRoleWithGuard(params: {
    targetUserId: string;
    nextRole: UserRole;
    bumpTokenVersion: boolean;
    checkLastActiveStaff: boolean;
    onNoActiveStaffLeft: () => never;
  }): Promise<void> {
    await db.transaction(async (tx) => {
      if (params.checkLastActiveStaff) {
        const [{ activeStaffCount }] = await tx
          .select({
            activeStaffCount: sql<number>`COUNT(*)::int`,
          })
          .from(users)
          .where(
            and(
              ne(users.id, params.targetUserId),
              eq(users.status, 'active'),
              inArray(users.role, ['company', 'admin'])
            )
          );
        if (Number(activeStaffCount || 0) < 1) {
          params.onNoActiveStaffLeft();
        }
      }

      const updateFields = params.bumpTokenVersion
        ? {
            role: params.nextRole,
            tokenVersion: sql`${users.tokenVersion} + 1`,
            updatedAt: new Date(),
          }
        : {
            role: params.nextRole,
            updatedAt: new Date(),
          };

      await tx.update(users).set(updateFields).where(eq(users.id, params.targetUserId));
    });
  },
};
