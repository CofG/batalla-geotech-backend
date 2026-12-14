import { and, eq, isNull, or, sql } from 'drizzle-orm';
import { db } from '../db/index.ts';
import {
  candidateProfiles,
  passwordResetTokens,
  users,
} from '../db/schema.ts';

export type UserRow = typeof users.$inferSelect;
export type CandidateProfileRow = typeof candidateProfiles.$inferSelect;
export type PasswordResetTokenRow = typeof passwordResetTokens.$inferSelect;

export const authRepository = {
  async findUserById(id: string): Promise<UserRow | undefined> {
    const [row] = await db.select().from(users).where(eq(users.id, id)).limit(1);
    return row;
  },

  async findUserByUid(uid: string): Promise<UserRow | undefined> {
    const [row] = await db.select().from(users).where(eq(users.uid, uid)).limit(1);
    return row;
  },

  async findUserByEmail(email: string): Promise<UserRow | undefined> {
    const [row] = await db.select().from(users).where(eq(users.email, email)).limit(1);
    return row;
  },

  async hasAnyStaffUser(): Promise<boolean> {
    const rows = await db
      .select({ id: users.id })
      .from(users)
      .where(or(eq(users.role, 'company'), eq(users.role, 'admin')))
      .limit(1);
    return rows.length > 0;
  },

  async createUser(values: typeof users.$inferInsert): Promise<UserRow> {
    const [row] = await db.insert(users).values(values).returning();
    return row;
  },

  async createCandidateWithProfile(
    userValues: typeof users.$inferInsert,
    profileValues: typeof candidateProfiles.$inferInsert
  ): Promise<UserRow> {
    return db.transaction(async (tx) => {
      const [userRow] = await tx.insert(users).values(userValues).returning();
      await tx.insert(candidateProfiles).values(profileValues);
      return userRow;
    });
  },

  async updateUser(
    id: string,
    values: Partial<typeof users.$inferInsert>
  ): Promise<UserRow> {
    const [row] = await db.update(users).set(values).where(eq(users.id, id)).returning();
    return row;
  },

  async upsertGoogleUserByUid(
    insertValues: typeof users.$inferInsert,
    updateValues: Partial<typeof users.$inferInsert>
  ): Promise<UserRow> {
    const [row] = await db
      .insert(users)
      .values(insertValues)
      .onConflictDoUpdate({
        target: users.uid,
        set: updateValues,
      })
      .returning();
    return row;
  },

  async ensureCandidateProfileExists(
    values: typeof candidateProfiles.$inferInsert
  ): Promise<void> {
    await db.insert(candidateProfiles).values(values).onConflictDoNothing();
  },

  async findProfileByUserId(userId: string): Promise<CandidateProfileRow | undefined> {
    const [row] = await db
      .select()
      .from(candidateProfiles)
      .where(eq(candidateProfiles.userId, userId))
      .limit(1);
    return row;
  },

  async upsertProfileAndSyncUserName(params: {
    profileInsert: typeof candidateProfiles.$inferInsert;
    profileUpdate: Partial<typeof candidateProfiles.$inferInsert>;
    userId: string;
    newFullName?: string;
  }): Promise<CandidateProfileRow> {
    return db.transaction(async (tx) => {
      const [row] = await tx
        .insert(candidateProfiles)
        .values(params.profileInsert)
        .onConflictDoUpdate({
          target: candidateProfiles.userId,
          set: params.profileUpdate,
        })
        .returning();

      if (params.newFullName) {
        await tx
          .update(users)
          .set({ fullName: params.newFullName, updatedAt: new Date() })
          .where(eq(users.id, params.userId));
      }

      return row;
    });
  },

  async replaceResetTokenForUser(params: {
    userId: string;
    tokenId: string;
    tokenHash: string;
    expiresAt: Date;
  }): Promise<void> {
    await db.transaction(async (tx) => {
      await tx
        .update(passwordResetTokens)
        .set({ usedAt: new Date() })
        .where(
          and(
            eq(passwordResetTokens.userId, params.userId),
            isNull(passwordResetTokens.usedAt)
          )
        );

      await tx.insert(passwordResetTokens).values({
        id: params.tokenId,
        userId: params.userId,
        tokenHash: params.tokenHash,
        expiresAt: params.expiresAt,
      });
    });
  },

  async findResetTokenByHash(tokenHash: string): Promise<PasswordResetTokenRow | undefined> {
    const [row] = await db
      .select()
      .from(passwordResetTokens)
      .where(eq(passwordResetTokens.tokenHash, tokenHash))
      .limit(1);
    return row;
  },

  /** Invalida todas las sesiones activas del usuario (cerrar sesión en todos lados). */
  async bumpTokenVersion(userId: string): Promise<void> {
    await db
      .update(users)
      .set({ tokenVersion: sql`${users.tokenVersion} + 1`, updatedAt: new Date() })
      .where(eq(users.id, userId));
  },

  /** Cambia la contraseña e invalida las sesiones anteriores. Devuelve el usuario actualizado. */
  async updatePasswordAndBumpVersion(userId: string, passwordHash: string): Promise<UserRow> {
    const [row] = await db
      .update(users)
      .set({
        passwordHash,
        tokenVersion: sql`${users.tokenVersion} + 1`,
        updatedAt: new Date(),
      })
      .where(eq(users.id, userId))
      .returning();
    return row;
  },

  /** Elimina al usuario; perfil, postulaciones y documentos se borran en cascada. */
  async deleteUserById(userId: string): Promise<void> {
    await db.delete(users).where(eq(users.id, userId));
  },

  async applyPasswordReset(userId: string, passwordHash: string): Promise<void> {
    const now = new Date();
    await db.transaction(async (tx) => {
      await tx
        .update(users)
        .set({
          passwordHash,
          tokenVersion: sql`${users.tokenVersion} + 1`,
          updatedAt: now,
        })
        .where(eq(users.id, userId));

      await tx
        .update(passwordResetTokens)
        .set({ usedAt: now })
        .where(
          and(
            eq(passwordResetTokens.userId, userId),
            isNull(passwordResetTokens.usedAt)
          )
        );
    });
  },
};
