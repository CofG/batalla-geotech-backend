import { AppError } from '../errors.ts';

/** Tamaño máximo por documento del postulante (igual que el límite del frontend). */
export const MAX_DOCUMENT_BYTES = 6 * 1024 * 1024;

type DetectedKind = 'pdf' | 'png' | 'jpeg' | 'doc' | 'docx';

const MIME_BY_KIND: Record<DetectedKind, string> = {
  pdf: 'application/pdf',
  png: 'image/png',
  jpeg: 'image/jpeg',
  doc: 'application/msword',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
};

const EXTENSIONS_BY_KIND: Record<DetectedKind, string[]> = {
  pdf: ['pdf'],
  png: ['png'],
  jpeg: ['jpg', 'jpeg'],
  doc: ['doc'],
  docx: ['docx'],
};

/** Detecta el tipo REAL del archivo por sus primeros bytes (no confía en el nombre). */
function detectKind(buf: Buffer): DetectedKind | null {
  if (buf.length >= 4 && buf.subarray(0, 4).toString('latin1') === '%PDF') return 'pdf';
  if (buf.length >= 8 && buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))) return 'png';
  if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return 'jpeg';
  if (buf.length >= 8 && buf.subarray(0, 8).equals(Buffer.from([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]))) return 'doc';
  if (buf.length >= 4 && buf[0] === 0x50 && buf[1] === 0x4b && buf[2] === 0x03 && buf[3] === 0x04) return 'docx';
  return null;
}

export interface ValidatedDocumentFile {
  /** Data URL normalizado con el MIME real detectado. */
  fileUrl: string;
  fileName: string;
}

/**
 * Valida un documento enviado por el postulante.
 * - Solo acepta archivos embebidos (data:...;base64) generados por el propio portal.
 * - Rechaza enlaces externos (http/https) para evitar phishing hacia RR. HH.
 * - Verifica tamaño real y tipo real (PDF, PNG, JPG, DOC, DOCX).
 * - '#' se permite solo como marcador de "documento de ejemplo" que usa el frontend actual.
 */
export function validateDocumentFile(input: {
  fileName?: string;
  fileUrl?: string;
}): ValidatedDocumentFile {
  const fileName = (input.fileName || '').replace(/[\r\n\\/]/g, '_').trim().slice(0, 180);
  const fileUrl = (input.fileUrl || '').trim();

  if (!fileName) {
    throw new AppError(400, 'El documento debe tener un nombre de archivo.');
  }

  if (fileUrl === '#') {
    return { fileUrl: '#', fileName };
  }

  const match = /^data:([^;,]*);base64,([A-Za-z0-9+/=\s]+)$/.exec(fileUrl);
  if (!match) {
    throw new AppError(
      400,
      `El archivo "${fileName}" no es válido. Adjunta el documento directamente desde tu equipo.`
    );
  }

  const base64 = match[2].replace(/\s/g, '');
  // Estimación previa sin decodificar (evita gastar memoria con archivos gigantes)
  if (Math.floor((base64.length * 3) / 4) > MAX_DOCUMENT_BYTES + 3) {
    throw new AppError(400, `El archivo "${fileName}" supera el límite máximo de 6 MB.`);
  }

  const buffer = Buffer.from(base64, 'base64');
  if (buffer.length === 0) {
    throw new AppError(400, `El archivo "${fileName}" está vacío.`);
  }
  if (buffer.length > MAX_DOCUMENT_BYTES) {
    throw new AppError(400, `El archivo "${fileName}" supera el límite máximo de 6 MB.`);
  }

  const kind = detectKind(buffer);
  if (!kind) {
    throw new AppError(
      400,
      `El archivo "${fileName}" no tiene un formato permitido (PDF, Word, PNG o JPG).`
    );
  }

  const ext = (fileName.split('.').pop() || '').toLowerCase();
  if (!EXTENSIONS_BY_KIND[kind].includes(ext)) {
    throw new AppError(
      400,
      `La extensión del archivo "${fileName}" no coincide con su contenido real.`
    );
  }

  return {
    fileUrl: `data:${MIME_BY_KIND[kind]};base64,${base64}`,
    fileName,
  };
}
