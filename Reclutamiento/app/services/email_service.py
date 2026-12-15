"""Envío de correos por SMTP (mismas variables y plantillas que backend/services/emailService.ts).

Si SMTP_HOST no está configurado no se envía nada y la app sigue funcionando.
"""
import html
import logging
import smtplib
import ssl
import threading
from email.message import EmailMessage

from Reclutamiento.app.core import config

log = logging.getLogger("reclutamiento")


def is_email_configured() -> bool:
    return bool(config.env("SMTP_HOST"))


def _company() -> str:
    return config.env("VITE_COMPANY_NAME", "BATALLA GEOTECH")


def _wrap(title: str, body_html: str) -> str:
    e = html.escape
    return f"""<!doctype html><html lang="es"><body style="font-family:Arial,sans-serif;background:#f7f7f7;padding:24px;color:#1e293b">
<div style="max-width:560px;margin:auto;background:#fff;border-radius:12px;padding:24px;border:1px solid #e2e8f0">
<h2 style="margin:0 0 4px;color:#D60000">{e(_company())}</h2>
<h3 style="margin:0 0 16px">{e(title)}</h3>
{body_html}
<p style="font-size:12px;color:#64748b;margin-top:24px">Este es un mensaje automático del Portal de Reclutamiento. No respondas a este correo.</p>
</div></body></html>"""


def send_email(to: str, subject: str, html_body: str) -> bool:
    """Envía un correo. Nunca lanza error. Devuelve True si se envió."""
    if not is_email_configured():
        return False
    port = int(config.env("SMTP_PORT", "587"))
    secure = config.env("SMTP_SECURE", "") == "true" or port == 465
    user = config.env("SMTP_USER")
    msg = EmailMessage()
    msg["From"] = config.env("SMTP_FROM") or user or "no-reply@localhost"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content("Abra este correo en un cliente compatible con HTML.")
    msg.add_alternative(html_body, subtype="html")
    try:
        ctx = ssl.create_default_context()
        if secure:
            server = smtplib.SMTP_SSL(config.env("SMTP_HOST"), port, context=ctx, timeout=20)
        else:
            server = smtplib.SMTP(config.env("SMTP_HOST"), port, timeout=20)
            server.starttls(context=ctx)
        with server:
            if user:
                server.login(user, config.env("SMTP_PASSWORD", "") or "")
            server.send_message(msg)
        return True
    except Exception as exc:
        log.error("[email] Error al enviar correo '%s': %s", subject, exc)
        return False


def send_password_reset_email(to: str, reset_url: str, token: str) -> bool:
    e = html.escape
    body = _wrap("Recuperación de contraseña", f"""<p>Recibimos una solicitud para restablecer tu contraseña.</p>
<p><a href="{e(reset_url)}" style="display:inline-block;background:#D60000;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:bold">Restablecer contraseña</a></p>
<p>O ingresa este código en el portal: <b style="font-family:monospace">{e(token)}</b></p>
<p>El enlace expira en 30 minutos. Si no fuiste tú, ignora este mensaje.</p>""")
    return send_email(to, f"{_company()} - Recupera tu contraseña", body)


def send_application_received_email(to: str, name: str, vacancy_title: str) -> bool:
    e = html.escape
    body = _wrap("Postulación recibida", f"""<p>Hola {e(name)},</p>
<p>Recibimos tu postulación a <b>{e(vacancy_title)}</b>. Te avisaremos por este medio cuando avance tu proceso.</p>""")
    return send_email(to, f"{_company()} - Postulación recibida: {vacancy_title}", body)


def send_application_status_email(to: str, name: str, vacancy_title: str, status: str) -> bool:
    e = html.escape
    body = _wrap("Actualización de tu postulación", f"""<p>Hola {e(name)},</p>
<p>Tu postulación a <b>{e(vacancy_title)}</b> cambió de estado a: <b>{e(status)}</b>.</p>
<p>Ingresa al portal para ver el detalle.</p>""")
    return send_email(to, f"{_company()} - Tu postulación: {status}", body)


def send_document_rejected_email(to: str, name: str, vacancy_title: str, document_name: str, comment: str) -> bool:
    e = html.escape
    body = _wrap("Documento observado", f"""<p>Hola {e(name)},</p>
<p>RR. HH. observó tu documento <b>{e(document_name)}</b> en la convocatoria <b>{e(vacancy_title)}</b>.</p>
<p><b>Motivo:</b> {e(comment)}</p>
<p>Ingresa al portal para volver a subirlo (subsanar).</p>""")
    return send_email(to, f"{_company()} - Documento observado", body)


def in_background(fn, *args) -> None:
    """Envía el correo sin hacer esperar la respuesta (como 'void sendX()' en Node)."""
    if not is_email_configured():
        return
    threading.Thread(target=fn, args=args, daemon=True).start()


__all__ = ["is_email_configured", "send_email", "send_password_reset_email", "send_application_received_email",
           "send_application_status_email", "send_document_rejected_email", "in_background"]
