import nodemailer, { type Transporter } from 'nodemailer';

/**
 * Envío de correos por SMTP (Gmail/Workspace, Resend, SendGrid, Brevo, etc.).
 * Si SMTP_HOST no está configurado, NO se envía nada y la app sigue funcionando igual.
 *
 * Variables .env:
 *   SMTP_HOST, SMTP_PORT (587), SMTP_SECURE (true si puerto 465),
 *   SMTP_USER, SMTP_PASSWORD, SMTP_FROM ("RR. HH. <no-reply@tudominio.com>")
 */

let transporter: Transporter | null = null;

export function isEmailConfigured(): boolean {
  return Boolean(process.env['SMTP_HOST']?.trim());
}

function getTransporter(): Transporter | null {
  if (!isEmailConfigured()) return null;
  if (transporter) return transporter;
  const port = Number(process.env['SMTP_PORT'] || 587);
  transporter = nodemailer.createTransport({
    host: process.env['SMTP_HOST']!.trim(),
    port,
    secure: (process.env['SMTP_SECURE'] || '').trim() === 'true' || port === 465,
    auth: process.env['SMTP_USER']
      ? { user: process.env['SMTP_USER'], pass: process.env['SMTP_PASSWORD'] || '' }
      : undefined,
  });
  return transporter;
}

function companyName(): string {
  return process.env['VITE_COMPANY_NAME']?.trim() || 'BATALLA GEOTECH';
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function wrapHtml(title: string, bodyHtml: string): string {
  return `<!doctype html><html lang="es"><body style="font-family:Arial,sans-serif;background:#f7f7f7;padding:24px;color:#1e293b">
<div style="max-width:560px;margin:auto;background:#fff;border-radius:12px;padding:24px;border:1px solid #e2e8f0">
<h2 style="margin:0 0 4px;color:#D60000">${escapeHtml(companyName())}</h2>
<h3 style="margin:0 0 16px">${escapeHtml(title)}</h3>
${bodyHtml}
<p style="font-size:12px;color:#64748b;margin-top:24px">Este es un mensaje automático del Portal de Reclutamiento. No respondas a este correo.</p>
</div></body></html>`;
}

/** Envía un correo. Nunca lanza error (solo registra en consola). Devuelve true si se envió. */
export async function sendEmail(to: string, subject: string, html: string): Promise<boolean> {
  const t = getTransporter();
  if (!t) return false;
  try {
    await t.sendMail({
      from: process.env['SMTP_FROM'] || process.env['SMTP_USER'] || `no-reply@localhost`,
      to,
      subject,
      html,
    });
    return true;
  } catch (err) {
    console.error('[email] Error al enviar correo:', subject, err);
    return false;
  }
}

export function sendPasswordResetEmail(to: string, resetUrl: string, token: string) {
  const html = wrapHtml(
    'Recuperación de contraseña',
    `<p>Recibimos una solicitud para restablecer tu contraseña.</p>
<p><a href="${escapeHtml(resetUrl)}" style="display:inline-block;background:#D60000;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:bold">Restablecer contraseña</a></p>
<p>O ingresa este código en el portal: <b style="font-family:monospace">${escapeHtml(token)}</b></p>
<p>El enlace expira en 30 minutos. Si no fuiste tú, ignora este mensaje.</p>`
  );
  return sendEmail(to, `${companyName()} - Recupera tu contraseña`, html);
}

export function sendApplicationReceivedEmail(to: string, name: string, vacancyTitle: string) {
  const html = wrapHtml(
    'Postulación recibida',
    `<p>Hola ${escapeHtml(name)},</p>
<p>Recibimos tu postulación a <b>${escapeHtml(vacancyTitle)}</b>. Te avisaremos por este medio cuando avance tu proceso.</p>`
  );
  return sendEmail(to, `${companyName()} - Postulación recibida: ${vacancyTitle}`, html);
}

export function sendApplicationStatusEmail(
  to: string,
  name: string,
  vacancyTitle: string,
  status: string
) {
  const html = wrapHtml(
    'Actualización de tu postulación',
    `<p>Hola ${escapeHtml(name)},</p>
<p>Tu postulación a <b>${escapeHtml(vacancyTitle)}</b> cambió de estado a: <b>${escapeHtml(status)}</b>.</p>
<p>Ingresa al portal para ver el detalle.</p>`
  );
  return sendEmail(to, `${companyName()} - Tu postulación: ${status}`, html);
}

export function sendDocumentRejectedEmail(
  to: string,
  name: string,
  vacancyTitle: string,
  documentName: string,
  comment: string
) {
  const html = wrapHtml(
    'Documento observado',
    `<p>Hola ${escapeHtml(name)},</p>
<p>RR. HH. observó tu documento <b>${escapeHtml(documentName)}</b> en la convocatoria <b>${escapeHtml(vacancyTitle)}</b>.</p>
<p><b>Motivo:</b> ${escapeHtml(comment)}</p>
<p>Ingresa al portal para volver a subirlo (subsanar).</p>`
  );
  return sendEmail(to, `${companyName()} - Documento observado`, html);
}
