import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sql from 'mssql';
import { buildDbConfig, closePool, execute, getPool, isAzureHost, query } from './index.ts';

const MIGRATIONS_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'migrations');

/**
 * Crea la base de datos si no existe (solo en un SQL Server propio).
 * En Azure SQL la base se crea desde el portal, porque crearla aquí tendría costo.
 */
export async function ensureDatabaseExists(): Promise<void> {
  if (isAzureHost()) return;
  const dbName = buildDbConfig().database!;
  const master = new sql.ConnectionPool(buildDbConfig('master'));
  try {
    await master.connect();
    await master
      .request()
      .input('name', sql.NVarChar(128), dbName)
      .query(
        `IF DB_ID(@name) IS NULL
         BEGIN
           DECLARE @stmt NVARCHAR(400) = N'CREATE DATABASE ' + QUOTENAME(@name);
           EXEC (@stmt);
         END`
      );
  } catch (err) {
    // Si el usuario no tiene permiso sobre master, se asume que la base ya existe.
    console.warn('[db] No se pudo comprobar/crear la base de datos:', (err as Error).message);
  } finally {
    await master.close().catch(() => undefined);
  }
}

/**
 * Ejecuta los scripts de backend/db/migrations en orden (001, 002, ...).
 * Cada script se aplica una sola vez y queda anotado en dbo.schema_migrations.
 */
export async function runMigrations(): Promise<void> {
  await ensureDatabaseExists();
  await getPool();

  await execute(`
    IF OBJECT_ID(N'dbo.schema_migrations', N'U') IS NULL
      CREATE TABLE dbo.schema_migrations (
        name        NVARCHAR(200) NOT NULL CONSTRAINT PK_schema_migrations PRIMARY KEY,
        applied_at  DATETIMEOFFSET(3) NOT NULL CONSTRAINT DF_schema_migrations_applied DEFAULT (SYSDATETIMEOFFSET())
      );`);

  const applied = new Set(
    (await query<{ name: string }>('SELECT name FROM dbo.schema_migrations')).map((r) => r.name)
  );

  const files = fs
    .readdirSync(MIGRATIONS_DIR)
    .filter((f) => f.toLowerCase().endsWith('.sql'))
    .sort();

  for (const file of files) {
    if (applied.has(file)) continue;
    const script = fs.readFileSync(path.join(MIGRATIONS_DIR, file), 'utf8');
    const batches = script
      .split(/^\s*GO\s*;?\s*$/im)
      .map((b) => b.trim())
      .filter(Boolean);

    for (const batch of batches) {
      await execute(batch);
    }
    await execute('INSERT INTO dbo.schema_migrations (name) VALUES (@name)', { name: file });
    console.log(`[db] Migración aplicada: ${file}`);
  }
}

// npm run db:migrate (opcional)  ->  tsx backend/db/migrate.ts
const isDirectEntry =
  Boolean(process.argv[1]) &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));

if (isDirectEntry) {
  runMigrations()
    .then(() => console.log('Tablas listas.'))
    .catch((err) => {
      console.error('Error al crear las tablas:', err);
      process.exitCode = 1;
    })
    .finally(() => closePool());
}
