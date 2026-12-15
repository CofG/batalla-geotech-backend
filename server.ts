import './config/env.ts';

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express, { type Express, type NextFunction, type Request, type Response } from 'express';
import compression from 'compression';
import { authRouter } from './routes/authRoutes.ts';
import { recruitmentRouter } from './routes/recruitmentRoutes.ts';
import { usersRouter } from './routes/usersRoutes.ts';
import { apiLimiter, jsonBodyParser, securityHeaders } from './middlewares/security.ts';
import { isAzureHost, pingDb } from './db/index.ts';
import { runMigrations } from './db/migrate.ts';
import { seedOnce } from './db/seed.ts';
import { fastapiHealth, fastapiProxy, startFastapi } from './fastapi.ts';
import { isEmailConfigured } from './services/emailService.ts';

const __filename = fileURLToPath(import.meta.url);
const IS_PRODUCTION = process.env['NODE_ENV'] === 'production';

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

function logStartupWarnings() {
  if (!process.env['SESSION_SECRET']?.trim()) {
    console.warn(
      '[seguridad] SESSION_SECRET no está definido: se usa uno temporal. Todas las sesiones se cerrarán al reiniciar el servidor. Defínelo en el .env.'
    );
  } else if (process.env['SESSION_SECRET'].trim().length < 32) {
    console.warn('[seguridad] SESSION_SECRET es muy corto. Usa al menos 32 caracteres aleatorios.');
  }
  if (!isEmailConfigured()) {
    console.warn(
      '[correo] SMTP_HOST no está configurado: no se enviarán correos (recuperación de contraseña, notificaciones).'
    );
  }
  if (!parseAllowedOrigins().length) {
    console.warn('[cors] FRONTEND_URL no está definido: el frontend no podrá llamar a la API desde otro origen.');
  }
  if (IS_PRODUCTION && !process.env['APP_URL']?.startsWith('http')) {
    console.warn('[config] APP_URL no está definido: los enlaces de los correos pueden ser incorrectos.');
  }
}

async function healthHandler(_req: Request, res: Response) {
  try {
    await pingDb();
    res.json({ ok: true, status: 'ok', database: 'ok', fastapi: await fastapiHealth(), service: 'batalla-geotech-backend' });
  } catch {
    res.status(503).json({
      ok: false, status: 'error', database: 'unreachable', fastapi: await fastapiHealth(), service: 'batalla-geotech-backend',
    });
  }
}

/**
 * Builds the pure Express API application (no Vite/frontend coupling)
 * so backend/ can run independently in its own repository.
 */
export function createApiApp(): Express {
  const app = express();
  app.set('trust proxy', 1);
  app.disable('x-powered-by');

  app.use(createCorsMiddleware());
  app.use(securityHeaders);
  app.use(compression());

  // Salud para el hosting / monitoreo (sin límite de solicitudes).
  app.get('/health', healthHandler);
  app.get('/api/health', healthHandler);

  app.use('/api', apiLimiter);
  // Rutas atendidas por FastAPI: se reenvían antes de leer el cuerpo (ver fastapi.ts).
  // Si FastAPI no está activa, las atiende este mismo backend Node.
  app.use('/api', fastapiProxy);
  app.use('/api', jsonBodyParser);

  // Layered REST API routes
  app.use('/api', authRouter);
  app.use('/api', recruitmentRouter);
  app.use('/api', usersRouter);

  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'Endpoint no encontrado.' });
  });

  // Errores no controlados (p. ej. JSON mal formado o cuerpo demasiado grande)
  app.use(
    (
      err: { type?: string; status?: number },
      _req: Request,
      res: Response,
      _next: NextFunction
    ) => {
      if (err?.type === 'entity.too.large') {
        return res.status(413).json({ error: 'El contenido enviado es demasiado grande.' });
      }
      if (err?.type === 'entity.parse.failed') {
        return res.status(400).json({ error: 'El formato de la solicitud no es válido.' });
      }
      console.error('[api] Error no controlado:', err);
      return res.status(err?.status || 500).json({ error: 'Error interno del servidor.' });
    }
  );

  return app;
}

/**
 * Prepara SQL Server al arrancar: crea las tablas que falten y, la primera vez,
 * carga los datos de ejemplo. Si la base no responde, la API arranca igual.
 */
async function prepareDatabase() {
  if (!process.env['SQLSERVER_HOST']?.trim()) {
    console.error('[db] Falta SQLSERVER_HOST: configura SQL Server en el .env (ver .env.example).');
    return;
  }
  // Azure SQL se pausa solo; al despertar tarda hasta un minuto: se reintenta.
  for (let attempt = 1; attempt <= 4; attempt++) {
    try {
      await runMigrations();
      await seedOnce();
      console.log(`[db] SQL Server listo (${isAzureHost() ? 'Azure SQL' : 'servidor propio'}).`);
      return;
    } catch (err) {
      const message = (err as Error).message;
      if (attempt === 4) {
        console.error('[db] No se pudo conectar o preparar SQL Server:', message);
        return;
      }
      console.warn(`[db] SQL Server no responde (intento ${attempt}/4): ${message}. Reintentando en 15 s...`);
      await new Promise((resolve) => setTimeout(resolve, 15000));
    }
  }
}

export async function startApiServer() {
  logStartupWarnings();
  await prepareDatabase();
  // FastAPI arranca en segundo plano: si falta Python, la API sigue funcionando con Node.
  startFastapi().catch((err) => console.error('[fastapi] No se pudo iniciar:', err));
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
