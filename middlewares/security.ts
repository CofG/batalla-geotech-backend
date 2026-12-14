import express, { type RequestHandler } from 'express';
import helmet from 'helmet';
import { rateLimit } from 'express-rate-limit';

const IS_PRODUCTION = process.env['NODE_ENV'] === 'production';

/**
 * Cabeceras de seguridad HTTP (Helmet).
 * - CSP solo en producción (en desarrollo Vite inyecta scripts que la CSP bloquearía).
 * - COOP "same-origin-allow-popups" para que siga funcionando el popup de Google/Firebase.
 * - frameguard desactivado: AI Studio muestra la app dentro de un iframe. Si publicas en tu
 *   propio dominio sin iframe, puedes activarlo (frameguard: { action: 'deny' }).
 */
export const securityHeaders: RequestHandler = helmet({
  contentSecurityPolicy: IS_PRODUCTION
    ? {
        useDefaults: false,
        directives: {
          defaultSrc: ["'self'"],
          scriptSrc: ["'self'", 'https://apis.google.com', 'https://www.gstatic.com'],
          styleSrc: ["'self'", "'unsafe-inline'", 'https://fonts.googleapis.com'],
          fontSrc: ["'self'", 'https://fonts.gstatic.com', 'data:'],
          imgSrc: ["'self'", 'data:', 'blob:', 'https:'],
          connectSrc: [
            "'self'",
            'https://*.googleapis.com',
            'https://*.firebaseio.com',
            'https://*.firebaseapp.com',
          ],
          frameSrc: [
            "'self'",
            'blob:',
            'data:',
            'https://*.firebaseapp.com',
            'https://accounts.google.com',
            'https://apis.google.com',
          ],
          objectSrc: ["'none'"],
          baseUri: ["'self'"],
          formAction: ["'self'"],
        },
      }
    : false,
  crossOriginOpenerPolicy: { policy: 'same-origin-allow-popups' },
  crossOriginEmbedderPolicy: false,
  // El frontend vive en otro dominio: permite que lea las respuestas de la API.
  crossOriginResourcePolicy: { policy: 'cross-origin' },
  frameguard: false,
  hsts: IS_PRODUCTION ? { maxAge: 60 * 60 * 24 * 180, includeSubDomains: true } : false,
  referrerPolicy: { policy: 'strict-origin-when-cross-origin' },
});

/**
 * Límite de tamaño del cuerpo JSON.
 * Solo las rutas que reciben archivos/imágenes en base64 aceptan hasta 15 MB;
 * el resto queda en 1 MB para evitar abusos de memoria.
 */
const smallJson = express.json({ limit: '1mb' });
const largeJson = express.json({ limit: '15mb' });

const LARGE_BODY_ROUTES: RegExp[] = [
  /^\/api\/applications\/?$/, // crear postulación (documentos)
  /^\/api\/applications\/[^/]+\/documents\/[^/]+\/resubmit\/?$/, // subsanar documento
  /^\/api\/vacancies(\/[^/]+)?\/?$/, // crear/editar convocatoria (imagen "sobre nosotros")
  /^\/api\/templates(\/[^/]+)?\/?$/, // plantillas (imagen)
];

export const jsonBodyParser: RequestHandler = (req, res, next) => {
  const isLarge = LARGE_BODY_ROUTES.some((re) => re.test(req.path));
  return (isLarge ? largeJson : smallJson)(req, res, next);
};

function limiter(windowMinutes: number, limit: number, message: string, skipSuccessful = false) {
  return rateLimit({
    windowMs: windowMinutes * 60 * 1000,
    limit,
    standardHeaders: 'draft-7',
    legacyHeaders: false,
    skipSuccessfulRequests: skipSuccessful,
    message: { error: message },
  });
}

/** Límite general para toda la API: 300 solicitudes por minuto por IP. */
export const apiLimiter = limiter(1, 300, 'Demasiadas solicitudes. Intenta nuevamente en un momento.');

/** Login: 10 intentos FALLIDOS cada 15 minutos por IP (los exitosos no cuentan). */
export const loginLimiter = limiter(
  15,
  10,
  'Demasiados intentos de inicio de sesión. Espera 15 minutos e intenta nuevamente.',
  true
);

/** Registro: 10 cuentas por hora por IP. */
export const registerLimiter = limiter(
  60,
  10,
  'Se alcanzó el límite de registros desde esta conexión. Intenta más tarde.'
);

/** Recuperación de contraseña: 5 solicitudes cada 15 minutos por IP. */
export const forgotPasswordLimiter = limiter(
  15,
  5,
  'Demasiadas solicitudes de recuperación. Espera 15 minutos.'
);

/** Uso del código de recuperación / cambio de contraseña: 10 intentos cada 15 minutos. */
export const resetPasswordLimiter = limiter(
  15,
  10,
  'Demasiados intentos. Espera 15 minutos e intenta nuevamente.'
);
