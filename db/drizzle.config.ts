import dotenv from 'dotenv';
dotenv.config();

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'drizzle-kit';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
// drizzle-kit busca el esquema con un glob: en Windows necesita "/" en vez de "\".
const schemaPath = path.resolve(__dirname, 'schema.ts').replace(/\\/g, '/');
const databaseUrl = process.env['DATABASE_URL']?.trim();
const useSsl = process.env['SQL_SSL'] === 'true';

export default defineConfig({
  schema: schemaPath,
  dialect: 'postgresql',
  dbCredentials: databaseUrl
    ? {
        url: databaseUrl,
      }
    : {
        host: process.env.SQL_HOST!,
        port: Number(process.env.SQL_PORT || 5432),
        user: process.env.SQL_ADMIN_USER || process.env.SQL_USER!,
        password: process.env.SQL_ADMIN_PASSWORD || process.env.SQL_PASSWORD!,
        database: process.env.SQL_DB_NAME!,
        ssl: useSsl ? { rejectUnauthorized: false } : false,
      },
});
