import type { Request, Response } from 'express';
import { sendHttpError } from '../errors.ts';
import { listUsers, updateUserRole, updateUserStatus } from '../services/usersService.ts';
import { recordAudit } from '../repositories/auditRepository.ts';

export const usersController = {
  async list(req: Request, res: Response) {
    try {
      const search = typeof req.query['search'] === 'string' ? req.query['search'] : undefined;
      const role = typeof req.query['role'] === 'string' ? req.query['role'] : undefined;
      const status = typeof req.query['status'] === 'string' ? req.query['status'] : undefined;
      const usersList = await listUsers({ search: search?.slice(0, 120), role, status });
      return res.json({ users: usersList });
    } catch (err) {
      return sendHttpError(res, 'usersController', err, 'No se pudo obtener el listado de usuarios.');
    }
  },

  async updateStatus(req: Request, res: Response) {
    try {
      const userId = String(req.params.id || '').trim();
      const updatedUser = await updateUserStatus(userId, req.body?.status, req.authUser!);
      void recordAudit({
        actor: req.authUser,
        action: 'user.status_changed',
        entityType: 'user',
        entityId: userId,
        details: { status: updatedUser.status, email: updatedUser.email },
        ipAddress: req.ip,
      });
      return res.json({ user: updatedUser });
    } catch (err) {
      return sendHttpError(res, 'usersController', err, 'No se pudo actualizar el estado del usuario.');
    }
  },

  async updateRole(req: Request, res: Response) {
    try {
      const userId = String(req.params.id || '').trim();
      const updatedUser = await updateUserRole(userId, req.body?.role, req.authUser!);
      void recordAudit({
        actor: req.authUser,
        action: 'user.role_changed',
        entityType: 'user',
        entityId: userId,
        details: { role: updatedUser.role, email: updatedUser.email },
        ipAddress: req.ip,
      });
      return res.json({ user: updatedUser });
    } catch (err) {
      return sendHttpError(res, 'usersController', err, 'No se pudo actualizar el rol del usuario.');
    }
  },
};
