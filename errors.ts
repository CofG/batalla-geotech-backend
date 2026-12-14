import type { Response } from 'express';

export class AppError extends Error {
  statusCode: number;

  constructor(statusCode: number, message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = 'AppError';
    this.statusCode = statusCode;
  }
}

export function isAppError(err: unknown): err is AppError {
  return err instanceof AppError;
}

export function handleDbError(context: string, err: unknown, fallbackMessage: string): never {
  if (isAppError(err)) {
    throw err;
  }
  console.error(`[db:${context}]`, err);
  throw new AppError(500, fallbackMessage, { cause: err });
}

export function sendHttpError(
  res: Response,
  context: string,
  err: unknown,
  fallbackMessage = 'Error interno del servidor.'
) {
  if (isAppError(err)) {
    return res.status(err.statusCode).json({ error: err.message });
  }
  console.error(`[${context}]`, err);
  return res.status(500).json({ error: fallbackMessage });
}
