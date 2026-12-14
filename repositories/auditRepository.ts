import crypto from 'node:crypto';
import { insertRow } from '../db/index.ts';

export interface AuditEntry {
  actor?: { id: string; email: string } | null;
  action: string;
  entityType: string;
  entityId?: string | null;
  details?: Record<string, unknown>;
  ipAddress?: string | null;
}

/**
 * Guarda un registro de auditoría. Nunca lanza error: si falla, solo lo reporta en
 * consola para no interrumpir la operación principal del usuario.
 */
export async function recordAudit(entry: AuditEntry): Promise<void> {
  try {
    await insertRow('audit_logs', {
      id: crypto.randomUUID(),
      actorUserId: entry.actor?.id ?? null,
      actorEmail: entry.actor?.email ?? null,
      action: entry.action,
      entityType: entry.entityType,
      entityId: entry.entityId ?? null,
      details: entry.details ?? null,
      ipAddress: entry.ipAddress ?? null,
    });
  } catch (err) {
    console.error('[audit] No se pudo registrar la auditoría:', entry.action, err);
  }
}
