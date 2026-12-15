/**
 * Puente con la API FastAPI (carpeta backend/Reclutamiento).
 *
 * - Inicia FastAPI solo (python -m uvicorn) y, la primera vez, crea su entorno
 *   de Python e instala las librerías (backend/Reclutamiento/.venv).
 * - Reenvía a FastAPI las rutas que ya están migradas (RUTAS_MIGRADAS).
 *   Las demás las sigue atendiendo el backend Node, así la página funciona
 *   completa en cada etapa de la migración.
 *
 * Variables opcionales: FASTAPI_PORT (8000), FASTAPI_AUTOSTART (true).
 */
import { spawn, spawnSync, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { RequestHandler } from 'express';
import { getSessionSecret } from './utils/password.ts';

const BACKEND_DIR = path.dirname(fileURLToPath(import.meta.url));
const APP_DIR = path.join(BACKEND_DIR, 'Reclutamiento');
const VENV_DIR = path.join(APP_DIR, '.venv');
const IS_WINDOWS = process.platform === 'win32';
const VENV_PYTHON = IS_WINDOWS
  ? path.join(VENV_DIR, 'Scripts', 'python.exe')
  : path.join(VENV_DIR, 'bin', 'python');

export const FASTAPI_PORT = Number(process.env['FASTAPI_PORT'] || 8000);

/**
 * Rutas /api que ya atiende FastAPI. Se agregan aquí a medida que se migran.
 * Ejemplo: '/api/vacancies' reenvía /api/vacancies y /api/vacancies/...
 */
export const RUTAS_MIGRADAS: string[] = [
  '/api/auth', // fase 2: registro, login, Google, recuperación, cambio de contraseña, sesión
  '/api/profile', // fase 2: perfil del postulante
  '/api/vacancies', // fase 3: convocatorias y sus exámenes
  '/api/templates', // fase 3: plantillas
  '/api/applications', // fase 4: postulaciones, documentos y evaluaciones rendidas
  '/api/submissions', // fase 4: calificación manual
  '/api/users', // fase 5: administración de usuarios
  '/api/account', // fase 5: descargar mis datos / eliminar mi cuenta
];

let child: ChildProcess | null = null;

function log(message: string) {
  console.log(`[fastapi] ${message}`);
}

/** Comprueba si FastAPI responde en /api/health. */
export function fastapiHealth(timeoutMs = 1500): Promise<'ok' | 'db-error' | 'off'> {
  return new Promise((resolve) => {
    const req = http.get(
      { host: '127.0.0.1', port: FASTAPI_PORT, path: '/api/health', timeout: timeoutMs },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200 ? 'ok' : 'db-error');
      }
    );
    req.on('timeout', () => req.destroy());
    req.on('error', () => resolve('off'));
  });
}

function findSystemPython(): { cmd: string; args: string[] } | null {
  const candidates = IS_WINDOWS
    ? [{ cmd: 'py', args: ['-3'] }, { cmd: 'python', args: [] }]
    : [{ cmd: 'python3', args: [] }, { cmd: 'python', args: [] }];
  for (const c of candidates) {
    const r = spawnSync(c.cmd, [...c.args, '--version'], { encoding: 'utf8' });
    if (r.status === 0 && /Python 3\.(1[1-9]|[2-9]\d)/.test(`${r.stdout}${r.stderr}`)) return c;
  }
  return null;
}

function run(cmd: string, args: string[]): Promise<number> {
  return new Promise((resolve) => {
    const p = spawn(cmd, args, { stdio: 'inherit' });
    p.on('exit', (code) => resolve(code ?? 1));
    p.on('error', () => resolve(1));
  });
}

/**
 * Crea backend/Reclutamiento/.venv e instala requirements.txt. Se reinstala solo si
 * requirements.txt cambió (se guarda una copia en .venv/requirements.instalado).
 */
async function ensureVenv(): Promise<boolean> {
  const reqFile = path.join(APP_DIR, 'requirements.txt');
  const stamp = path.join(VENV_DIR, 'requirements.instalado');
  const wanted = fs.readFileSync(reqFile, 'utf8');
  const installed = fs.existsSync(stamp) ? fs.readFileSync(stamp, 'utf8') : null;
  if (fs.existsSync(VENV_PYTHON) && installed === wanted) return true;

  if (!fs.existsSync(VENV_PYTHON)) {
    const py = findSystemPython();
    if (!py) {
      log('No se encontró Python 3.11 o superior. Instálelo desde https://www.python.org para usar FastAPI.');
      return false;
    }
    log('Preparando el entorno de Python por primera vez (puede tardar un minuto)...');
    if ((await run(py.cmd, [...py.args, '-m', 'venv', VENV_DIR])) !== 0) {
      log('No se pudo crear el entorno de Python.');
      return false;
    }
  } else {
    log('Actualizando las librerías de Python...');
  }
  const pipArgs = ['-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', reqFile];
  if ((await run(VENV_PYTHON, pipArgs)) !== 0) {
    log('No se pudieron instalar las librerías de Python (revise la conexión a internet).');
    return false;
  }
  fs.writeFileSync(stamp, wanted, 'utf8');
  return true;
}

/** Estado de FastAPI, revisado cada pocos segundos. Si no está activa, Node atiende todo. */
let fastapiUp = false;
const watcher = setInterval(async () => {
  const was = fastapiUp;
  fastapiUp = (await fastapiHealth(1000)) !== 'off';
  if (was && !fastapiUp) log('No responde: Node atiende todas las rutas mientras tanto.');
  if (!was && fastapiUp) log(`Activa: atiende ${RUTAS_MIGRADAS.join(', ') || '(ninguna ruta aún)'}.`);
}, 3000);
watcher.unref();

/** Inicia FastAPI en segundo plano. No bloquea ni detiene al servidor Node si falla. */
export async function startFastapi(): Promise<void> {
  if (process.env['FASTAPI_AUTOSTART']?.trim().toLowerCase() === 'false') return;
  if ((await fastapiHealth()) !== 'off') {
    log(`Ya estaba activa en el puerto ${FASTAPI_PORT}.`);
    fastapiUp = true;
    return;
  }
  if (!(await ensureVenv())) return;

  child = spawn(
    VENV_PYTHON,
    ['-m', 'uvicorn', 'Reclutamiento.app.main:app', '--host', '127.0.0.1', '--port', String(FASTAPI_PORT)],
    {
      cwd: BACKEND_DIR,
      // Mismo secreto de sesión que Node: un usuario que inicia sesión en uno sirve en el otro.
      env: { ...process.env, SESSION_SECRET: getSessionSecret(), PYTHONIOENCODING: 'utf-8' },
      stdio: ['ignore', 'pipe', 'pipe'],
    }
  );
  const forward = (chunk: Buffer) => {
    for (const line of chunk.toString('utf8').split(/\r?\n/)) if (line.trim()) console.log(line.startsWith('[fastapi]') ? line : `[fastapi] ${line}`);
  };
  child.stdout?.on('data', forward);
  child.stderr?.on('data', forward);
  child.on('exit', (code) => {
    if (code !== null && code !== 0) log(`Se detuvo (código ${code}).`);
    child = null;
  });

  const stop = () => child?.kill();
  process.once('exit', stop);
  process.once('SIGINT', () => { stop(); process.exit(0); });
  process.once('SIGTERM', () => { stop(); process.exit(0); });
}

/** Reenvía a FastAPI las peticiones de RUTAS_MIGRADAS (debe ir antes de leer el cuerpo JSON). */
export const fastapiProxy: RequestHandler = (req, res, next) => {
  const url = req.originalUrl;
  const migrada = RUTAS_MIGRADAS.some((p) => url === p || url.startsWith(`${p}/`) || url.startsWith(`${p}?`));
  // Si FastAPI no está activa (p. ej. falta Python), la ruta la sigue atendiendo Node.
  if (!migrada || !fastapiUp) return next();

  const upstream = http.request(
    {
      host: '127.0.0.1',
      port: FASTAPI_PORT,
      method: req.method,
      path: url,
      headers: { ...req.headers, 'x-forwarded-for': req.ip || '', host: `127.0.0.1:${FASTAPI_PORT}` },
    },
    (up) => {
      res.status(up.statusCode || 502);
      for (const [k, v] of Object.entries(up.headers)) if (v !== undefined) res.setHeader(k, v);
      up.pipe(res);
    }
  );
  upstream.on('error', () => {
    if (!res.headersSent) res.status(503).json({ error: 'El servicio FastAPI no está disponible.' });
  });
  req.pipe(upstream);
};
