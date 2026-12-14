import '../config/env.ts';
import sql from 'mssql';

/**
 * ConexiÃ³n a SQL Server / Azure SQL.
 *
 * Variables (en backend/.env o en el .env de la raÃ­z):
 *   SQLSERVER_HOST      servidor. Ej: miservidor.database.windows.net  o  localhost\SQLEXPRESS
 *   SQLSERVER_PORT      1433 por defecto
 *   SQLSERVER_DB        nombre de la base
 *   SQLSERVER_USER      usuario SQL
 *   SQLSERVER_PASSWORD  contraseÃ±a
 *   SQLSERVER_ENCRYPT   true por defecto (obligatorio en Azure)
 *   SQLSERVER_TRUST_CERT  true solo en un SQL Server local con certificado propio
 *
 * No se usan las variables SQL_* antiguas: AI Studio las rellena con su PostgreSQL.
 */

function env(name: string): string | undefined {
  return process.env[name]?.trim() || undefined;
}

export function isAzureHost(): boolean {
  return /\.database\.windows\.net$/i.test((env('SQLSERVER_HOST') || '').split('\\')[0]);
}

export function buildDbConfig(database?: string): sql.config {
  const rawHost = env('SQLSERVER_HOST') || 'localhost';
  // "servidor\INSTANCIA" (p. ej. localhost\SQLEXPRESS) => instancia con nombre.
  const [server, instanceName] = rawHost.split('\\');
  const port = Number(env('SQLSERVER_PORT') || 0) || undefined;

  return {
    server,
    ...(instanceName ? {} : { port: port || 1433 }),
    database: database ?? env('SQLSERVER_DB') ?? 'Reclutamiento',
    user: env('SQLSERVER_USER'),
    password: env('SQLSERVER_PASSWORD'),
    pool: {
      max: Number(process.env['SQL_POOL_MAX'] || 10),
      min: 0,
      idleTimeoutMillis: 30000,
    },
    connectionTimeout: 60000,
    requestTimeout: 60000,
    options: {
      encrypt: (env('SQLSERVER_ENCRYPT') || 'true').toLowerCase() !== 'false',
      trustServerCertificate: (env('SQLSERVER_TRUST_CERT') || 'false').toLowerCase() === 'true',
      ...(instanceName ? { instanceName } : {}),
      enableArithAbort: true,
    },
  };
}

let poolPromise: Promise<sql.ConnectionPool> | null = null;

export function getPool(): Promise<sql.ConnectionPool> {
  if (!poolPromise) {
    const pool = new sql.ConnectionPool(buildDbConfig());
    pool.on('error', (err) => console.error('[db] Error en el pool de SQL Server:', err));
    poolPromise = pool.connect().catch((err) => {
      poolPromise = null;
      throw err;
    });
  }
  return poolPromise;
}

export async function closePool(): Promise<void> {
  if (!poolPromise) return;
  const pool = await poolPromise.catch(() => null);
  poolPromise = null;
  await pool?.close();
}

export type Tx = sql.Transaction;
export type Params = Record<string, unknown>;

/** Asigna cada parÃ¡metro con el tipo correcto de SQL Server. */
function bindParams(request: sql.Request, params: Params) {
  for (const [name, value] of Object.entries(params)) {
    if (value === null || value === undefined) {
      request.input(name, sql.NVarChar(sql.MAX), null);
    } else if (value instanceof Date) {
      request.input(name, sql.DateTimeOffset(3), value);
    } else if (typeof value === 'boolean') {
      request.input(name, sql.Bit, value);
    } else if (typeof value === 'number') {
      if (Number.isInteger(value) && Math.abs(value) <= 2147483647) {
        request.input(name, sql.Int, value);
      } else {
        request.input(name, sql.Float, value);
      }
    } else if (typeof value === 'string') {
      request.input(name, sql.NVarChar(sql.MAX), value);
    } else {
      // Arreglos y objetos se guardan como JSON (y se leen con OPENJSON o parseJson).
      request.input(name, sql.NVarChar(sql.MAX), JSON.stringify(value));
    }
  }
}

async function newRequest(tx?: Tx): Promise<sql.Request> {
  return tx ? new sql.Request(tx) : (await getPool()).request();
}

/** Ejecuta una consulta y devuelve las filas. Los parÃ¡metros se usan como @nombre. */
export async function query<T = Record<string, unknown>>(
  text: string,
  params: Params = {},
  tx?: Tx
): Promise<T[]> {
  const request = await newRequest(tx);
  bindParams(request, params);
  const result = await request.query(text);
  return (result.recordset || []) as T[];
}

export async function queryOne<T = Record<string, unknown>>(
  text: string,
  params: Params = {},
  tx?: Tx
): Promise<T | undefined> {
  const rows = await query<T>(text, params, tx);
  return rows[0];
}

/** Ejecuta INSERT/UPDATE/DELETE y devuelve cuÃ¡ntas filas cambiaron. */
export async function execute(text: string, params: Params = {}, tx?: Tx): Promise<number> {
  const request = await newRequest(tx);
  bindParams(request, params);
  const result = await request.query(text);
  return (result.rowsAffected || []).reduce((a, b) => a + b, 0);
}

/** Ejecuta fn dentro de una transacciÃ³n: si algo falla, se deshace todo. */
export async function withTransaction<T>(fn: (tx: Tx) => Promise<T>): Promise<T> {
  const pool = await getPool();
  const tx = new sql.Transaction(pool);
  await tx.begin();
  try {
    const result = await fn(tx);
    await tx.commit();
    return result;
  } catch (err) {
    try {
      await tx.rollback();
    } catch {
      // La transacciÃ³n ya pudo haberse cancelado por el propio error.
    }
    throw err;
  }
}

/** Lee una columna JSON guardada como texto. */
export function parseJson<T>(value: unknown, fallback: T): T {
  if (value === null || value === undefined || value === '') return fallback;
  if (typeof value !== 'string') return value as T;
  try {
    return JSON.parse(value) as T;
  } catch {
    return fallback;
  }
}

// ---------------------------------------------------------------------------
// Ayudas para trabajar con filas: la base usa snake_case y el cÃ³digo camelCase.
// ---------------------------------------------------------------------------

/** Columnas guardadas como JSON (texto) en cada tabla. */
const JSON_COLUMNS: Record<string, string[]> = {
  audit_logs: ['details'],
  vacancy_templates: [
    'requirements',
    'selection_process',
    'benefits',
    'measurement_requirements',
    'required_documents',
  ],
  job_applications: ['candidate_profile_snapshot'],
};

const toSnake = (key: string) => key.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);
const toCamel = (key: string) => key.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());

/** Convierte una fila de la base (snake_case) al formato del cÃ³digo (camelCase). */
export function camelize<T>(row: Record<string, unknown> | undefined, table?: string): T {
  if (!row) return row as T;
  const jsonCols = table ? JSON_COLUMNS[table] || [] : [];
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(row)) {
    out[toCamel(key)] = jsonCols.includes(key) ? parseJson(value, null) : value;
  }
  return out as T;
}

export function camelizeAll<T>(rows: Record<string, unknown>[], table?: string): T[] {
  return rows.map((row) => camelize<T>(row, table));
}

/** INSERT con valores en camelCase. Devuelve la fila creada. */
export async function insertRow<T>(
  table: string,
  values: Record<string, unknown>,
  tx?: Tx
): Promise<T> {
  const entries = Object.entries(values).filter(([, v]) => v !== undefined);
  const cols = entries.map(([k]) => `[${toSnake(k)}]`).join(', ');
  const params: Params = {};
  const placeholders = entries
    .map(([, v], i) => {
      params[`p${i}`] = v;
      return `@p${i}`;
    })
    .join(', ');
  const row = await queryOne<Record<string, unknown>>(
    `INSERT INTO dbo.[${table}] (${cols}) OUTPUT INSERTED.* VALUES (${placeholders})`,
    params,
    tx
  );
  return camelize<T>(row, table);
}

/** INSERT de varias filas (una por una, dentro de la misma transacciÃ³n si se da). */
export async function insertRows(
  table: string,
  rows: Record<string, unknown>[],
  tx?: Tx
): Promise<void> {
  for (const values of rows) {
    const entries = Object.entries(values).filter(([, v]) => v !== undefined);
    const cols = entries.map(([k]) => `[${toSnake(k)}]`).join(', ');
    const params: Params = {};
    const placeholders = entries
      .map(([, v], i) => {
        params[`p${i}`] = v;
        return `@p${i}`;
      })
      .join(', ');
    await execute(`INSERT INTO dbo.[${table}] (${cols}) VALUES (${placeholders})`, params, tx);
  }
}

/**
 * UPDATE por id con valores en camelCase. `extraSet` permite expresiones SQL
 * (por ejemplo "[token_version] = [token_version] + 1"). Devuelve la fila actualizada.
 */
export async function updateById<T>(
  table: string,
  id: string,
  values: Record<string, unknown>,
  tx?: Tx,
  extraSet: string[] = []
): Promise<T | undefined> {
  const entries = Object.entries(values).filter(([, v]) => v !== undefined);
  const params: Params = { id };
  const sets = entries.map(([k, v], i) => {
    params[`p${i}`] = v;
    return `[${toSnake(k)}] = @p${i}`;
  });
  sets.push(...extraSet);
  if (sets.length === 0) {
    const row = await queryOne<Record<string, unknown>>(
      `SELECT * FROM dbo.[${table}] WHERE id = @id`,
      params,
      tx
    );
    return row ? camelize<T>(row, table) : undefined;
  }
  const row = await queryOne<Record<string, unknown>>(
    `UPDATE dbo.[${table}] SET ${sets.join(', ')} OUTPUT INSERTED.* WHERE id = @id`,
    params,
    tx
  );
  return row ? camelize<T>(row, table) : undefined;
}

/** Comprueba que la base responde (para /api/health). */
export async function pingDb(): Promise<void> {
  await query('SELECT 1 AS ok');
}

export { sql };
