import dotenv from 'dotenv';
dotenv.config();

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import { createServer as createViteServer } from 'vite';
import { authRouter } from './routes/authRoutes.ts';
import { recruitmentRouter } from './routes/recruitmentRoutes.ts';
import { usersRouter } from './routes/usersRoutes.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

const PORT = Number(process.env['PORT'] || 3000);
const IS_PRODUCTION = process.env['NODE_ENV'] === 'production';

export async function startServer() {
  const app = express();
  app.set('trust proxy', 1);
  app.use(express.json({ limit: '15mb' }));

  // Layered REST API routes
  app.use('/api', authRouter);
  app.use('/api', recruitmentRouter);
  app.use('/api', usersRouter);

  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'Endpoint no encontrado.' });
  });

  if (IS_PRODUCTION) {
    const distPath = path.resolve(ROOT_DIR, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  } else {
    const vite = await createViteServer({
      configFile: path.resolve(ROOT_DIR, 'vite.config.ts'),
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Servidor Batalla Geotech iniciado en http://0.0.0.0:${PORT}`);
  });
}

// Allow running `tsx backend/server.ts` directly as well as via root `server.ts`
const isDirectEntry =
  Boolean(process.argv[1]) &&
  path.resolve(process.argv[1]) === path.resolve(__filename);

if (isDirectEntry) {
  startServer().catch((err) => {
    console.error('Error al iniciar el servidor:', err);
    process.exit(1);
  });
}
