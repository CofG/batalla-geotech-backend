// Crea la base de datos (DATABASE_URL o SQL_DB_NAME) si todavía no existe.
// Uso: npm run db:create (lo llama también npm run setup).
import dotenv from 'dotenv';
dotenv.config();

import pg from 'pg';

const databaseUrl = process.env['DATABASE_URL']?.trim();
const useSsl = (process.env['SQL_SSL'] || '').trim().toLowerCase() === 'true';

let dbName: string;
let clientConfig: pg.ClientConfig;

if (databaseUrl) {
  const url = new URL(databaseUrl);
  dbName = decodeURIComponent(url.pathname.replace(/^\//, ''));
  url.pathname = '/postgres';
  clientConfig = { connectionString: url.toString(), ssl: useSsl ? { rejectUnauthorized: false } : false };
} else {
  dbName = (process.env['SQL_DB_NAME'] || '').trim();
  clientConfig = {
    host: process.env['SQL_HOST'],
    port: Number(process.env['SQL_PORT'] || 5432),
    user: process.env['SQL_ADMIN_USER'] || process.env['SQL_USER'],
    password: process.env['SQL_ADMIN_PASSWORD'] || process.env['SQL_PASSWORD'],
    database: 'postgres',
    ssl: useSsl ? { rejectUnauthorized: false } : false,
  };
}

if (!/^[A-Za-z0-9_]+$/.test(dbName)) {
  console.error('Nombre de base vacío o inválido en .env (solo letras, números y _).');
  process.exit(1);
}

const client = new pg.Client(clientConfig);

try {
  await client.connect();
  const exists = await client.query('SELECT 1 FROM pg_database WHERE datname = $1', [dbName]);
  if (exists.rowCount) {
    console.log(`La base "${dbName}" ya existe.`);
  } else {
    await client.query(`CREATE DATABASE "${dbName}" ENCODING 'UTF8'`);
    console.log(`Base "${dbName}" creada.`);
  }
} catch (err) {
  const msg = err instanceof Error ? err.message : String(err);
  console.error('No se pudo conectar a PostgreSQL:', msg);
  console.error('Revisa que PostgreSQL esté encendido y los datos de conexión del .env.');
  process.exitCode = 1;
} finally {
  await client.end().catch(() => {});
}
