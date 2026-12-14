import {
  camelize,
  execute,
  insertRow,
  queryOne,
  updateById,
  withTransaction,
} from '../db/index.ts';
import type {
  CandidateProfileRow,
  InsertOf,
  PasswordResetTokenRow,
  UserRow,
} from '../db/types.ts';

export type { UserRow, CandidateProfileRow, PasswordResetTokenRow };

type UserInsert = InsertOf<UserRow, 'id' | 'email' | 'fullName'>;
type ProfileInsert = InsertOf<CandidateProfileRow, 'id' | 'userId' | 'email'>;

const BUMP_TOKEN = '[token_version] = [token_version] + 1';

export const authRepository = {
  async findUserById(id: string): Promise<UserRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.users WHERE id = @id', { id });
    return row ? camelize<UserRow>(row) : undefined;
  },

  async findUserByUid(uid: string): Promise<UserRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.users WHERE uid = @uid', { uid });
    return row ? camelize<UserRow>(row) : undefined;
  },

  async findUserByEmail(email: string): Promise<UserRow | undefined> {
    const row = await queryOne('SELECT TOP 1 * FROM dbo.users WHERE email = @email', { email });
    return row ? camelize<UserRow>(row) : undefined;
  },

  async hasAnyStaffUser(): Promise<boolean> {
    const row = await queryOne(
      "SELECT TOP 1 id FROM dbo.users WHERE role IN (N'company', N'admin')"
    );
    return Boolean(row);
  },

  async createUser(values: UserInsert): Promise<UserRow> {
    return insertRow<UserRow>('users', { ...values });
  },

  async createCandidateWithProfile(
    userValues: UserInsert,
    profileValues: ProfileInsert
  ): Promise<UserRow> {
    return withTransaction(async (tx) => {
      const userRow = await insertRow<UserRow>('users', { ...userValues }, tx);
      await insertRow('candidate_profiles', { ...profileValues }, tx);
      return userRow;
    });
  },

  async updateUser(id: string, values: Partial<UserRow>): Promise<UserRow> {
    return (await updateById<UserRow>('users', id, { ...values }))!;
  },

  /** Crea la cuenta de Google o, si ya existe ese uid, la actualiza. */
  async upsertGoogleUserByUid(
    insertValues: UserInsert,
    updateValues: Partial<UserRow>
  ): Promise<UserRow> {
    return withTransaction(async (tx) => {
      const existing = await queryOne<{ id: string }>(
        'SELECT TOP 1 id FROM dbo.users WITH (UPDLOCK, HOLDLOCK) WHERE uid = @uid',
        { uid: insertValues.uid ?? null },
        tx
      );
      if (existing) {
        return (await updateById<UserRow>('users', existing.id, { ...updateValues }, tx))!;
      }
      return insertRow<UserRow>('users', { ...insertValues }, tx);
    });
  },

  async ensureCandidateProfileExists(values: ProfileInsert): Promise<void> {
    await withTransaction(async (tx) => {
      const existing = await queryOne(
        'SELECT TOP 1 id FROM dbo.candidate_profiles WITH (UPDLOCK, HOLDLOCK) WHERE user_id = @userId OR id = @id',
        { userId: values.userId, id: values.id },
        tx
      );
      if (!existing) await insertRow('candidate_profiles', { ...values }, tx);
    });
  },

  async findProfileByUserId(userId: string): Promise<CandidateProfileRow | undefined> {
    const row = await queryOne(
      'SELECT TOP 1 * FROM dbo.candidate_profiles WHERE user_id = @userId',
      { userId }
    );
    return row ? camelize<CandidateProfileRow>(row) : undefined;
  },

  async upsertProfileAndSyncUserName(params: {
    profileInsert: ProfileInsert;
    profileUpdate: Partial<CandidateProfileRow>;
    userId: string;
    newFullName?: string;
  }): Promise<CandidateProfileRow> {
    return withTransaction(async (tx) => {
      const existing = await queryOne<{ id: string }>(
        'SELECT TOP 1 id FROM dbo.candidate_profiles WITH (UPDLOCK, HOLDLOCK) WHERE user_id = @userId',
        { userId: params.profileInsert.userId },
        tx
      );
      const row = existing
        ? (await updateById<CandidateProfileRow>(
            'candidate_profiles',
            existing.id,
            { ...params.profileUpdate },
            tx
          ))!
        : await insertRow<CandidateProfileRow>(
            'candidate_profiles',
            { ...params.profileInsert },
            tx
          );

      if (params.newFullName) {
        await updateById(
          'users',
          params.userId,
          { fullName: params.newFullName, updatedAt: new Date() },
          tx
        );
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
    await withTransaction(async (tx) => {
      await execute(
        'UPDATE dbo.password_reset_tokens SET used_at = @now WHERE user_id = @userId AND used_at IS NULL',
        { now: new Date(), userId: params.userId },
        tx
      );
      await insertRow(
        'password_reset_tokens',
        {
          id: params.tokenId,
          userId: params.userId,
          tokenHash: params.tokenHash,
          expiresAt: params.expiresAt,
        },
        tx
      );
    });
  },

  async findResetTokenByHash(tokenHash: string): Promise<PasswordResetTokenRow | undefined> {
    const row = await queryOne(
      'SELECT TOP 1 * FROM dbo.password_reset_tokens WHERE token_hash = @tokenHash',
      { tokenHash }
    );
    return row ? camelize<PasswordResetTokenRow>(row) : undefined;
  },

  /** Invalida todas las sesiones activas del usuario (cerrar sesión en todos lados). */
  async bumpTokenVersion(userId: string): Promise<void> {
    await updateById('users', userId, { updatedAt: new Date() }, undefined, [BUMP_TOKEN]);
  },

  /** Cambia la contraseña e invalida las sesiones anteriores. Devuelve el usuario actualizado. */
  async updatePasswordAndBumpVersion(userId: string, passwordHash: string): Promise<UserRow> {
    return (await updateById<UserRow>(
      'users',
      userId,
      { passwordHash, updatedAt: new Date() },
      undefined,
      [BUMP_TOKEN]
    ))!;
  },

  /**
   * Elimina al usuario; perfil, postulaciones y documentos se borran en cascada.
   * Las referencias "NO ACTION" (convocatorias creadas, documentos revisados) se
   * ponen en NULL antes, igual que hacía PostgreSQL con ON DELETE SET NULL.
   */
  async deleteUserById(userId: string): Promise<void> {
    await withTransaction(async (tx) => {
      await execute(
        'UPDATE dbo.vacancies SET created_by_user_id = NULL WHERE created_by_user_id = @userId',
        { userId },
        tx
      );
      await execute(
        'UPDATE dbo.application_documents SET reviewed_by_user_id = NULL WHERE reviewed_by_user_id = @userId',
        { userId },
        tx
      );
      await execute('DELETE FROM dbo.users WHERE id = @userId', { userId }, tx);
    });
  },

  async applyPasswordReset(userId: string, passwordHash: string): Promise<void> {
    const now = new Date();
    await withTransaction(async (tx) => {
      await updateById('users', userId, { passwordHash, updatedAt: now }, tx, [BUMP_TOKEN]);
      await execute(
        'UPDATE dbo.password_reset_tokens SET used_at = @now WHERE user_id = @userId AND used_at IS NULL',
        { now, userId },
        tx
      );
    });
  },
};
