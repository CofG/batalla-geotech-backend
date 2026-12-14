import dotenv from 'dotenv';
dotenv.config();

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express, { type Express, type NextFunction, type Request, type Response } from 'express';
import { authRouter } from './routes/authRoutes.ts';
import { recruitmentRouter } from './routes/recruitmentRoutes.ts';
import { usersRouter } from './routes/usersRoutes.ts';

const __filename = fileURLToPath(import.meta.url);

function parseAllowedOrigins(): string[] {
  const raw = process.env['FRONTEND_URL']?.trim() || '';
  if (!raw) return [];
  return raw
    .split(',')
    .map((origin) => origin.trim().replace(/\/+$/, ''))
    .filter(Boolean);
}

function createCorsMiddleware() {
  const allowedOrigins = new Set(parseAllowedOrigins());

  return (req: Request, res: Response, next: NextFunction) => {
    const requestOrigin = req.headers.origin?.trim().replace(/\/+$/, '');
    const isAllowed = Boolean(requestOrigin && allowedOrigins.has(requestOrigin));

    if (isAllowed && requestOrigin) {
      res.setHeader('Access-Control-Allow-Origin', requestOrigin);
      res.setHeader('Vary', 'Origin');
      res.setHeader('Access-Control-Allow-Credentials', 'true');
      res.setHeader(
        'Access-Control-Allow-Headers',
        'Content-Type, Authorization, X-Requested-With'
      );
      res.setHeader(
        'Access-Control-Allow-Methods',
        'GET, POST, PUT, PATCH, DELETE, OPTIONS'
      );
    }

    if (req.method === 'OPTIONS') {
      if (isAllowed) {
        return res.status(204).end();
      }
      if (!requestOrigin) {
        return res.status(204).end();
      }
      return res.status(403).json({ error: 'Origen no autorizado por política CORS.' });
    }

    return next();
  };
}

/**
 * Builds the pure Express API application (no Vite/frontend coupling)
 * so backend/ can run independently in its own repository.
 */
export function createApiApp(): Express {
  const app = express();
  app.set('trust proxy', 1);
  app.use(createCorsMiddleware());
  app.use(express.json({ limit: '15mb' }));

  app.get('/health', (_req, res) => {
    res.json({ ok: true, service: 'batalla-geotech-backend' });
  });

  // Layered REST API routes
  app.use('/api', authRouter);
  app.use('/api', recruitmentRouter);
  app.use('/api', usersRouter);

  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'Endpoint no encontrado.' });
  });

  return app;
}

export async function startApiServer() {
  const port = Number(process.env['PORT'] || 3001);
  const app = createApiApp();

  app.listen(port, '0.0.0.0', () => {
    console.log(`API Batalla Geotech iniciada en http://0.0.0.0:${port}`);
  });
}

// Allow running `tsx server.ts` directly inside backend/
const isDirectEntry =
  Boolean(process.argv[1]) &&
  path.resolve(process.argv[1]) === path.resolve(__filename);

if (isDirectEntry) {
  startApiServer().catch((err) => {
    console.error('Error al iniciar el backend:', err);
    process.exit(1);
  });
}
