"""Verificación de tokens de Google (Firebase Authentication), igual que firebase-admin en Node."""
import json
import logging

import google.auth.transport.requests
from google.oauth2 import id_token

from Reclutamiento.app.core import config

log = logging.getLogger("reclutamiento")
_request = google.auth.transport.requests.Request()


def _project_id() -> str | None:
    value = config.env("FIREBASE_PROJECT_ID")
    if value:
        return value
    # Proyecto completo: firebase-applet-config.json en la raíz.
    # Repositorio solo de backend: config/firebaseProject.json.
    for path in (config.ROOT_DIR / "firebase-applet-config.json", config.BACKEND_DIR / "config" / "firebaseProject.json"):
        try:
            project_id = json.loads(path.read_text(encoding="utf-8")).get("projectId")
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
        if project_id:
            return project_id
    return None


PROJECT_ID = _project_id()


def verify_id_token(token: str) -> dict:
    """Devuelve los datos del token (uid, email, email_verified, name, picture) o lanza ValueError."""
    if not PROJECT_ID:
        raise ValueError("Falta el projectId de Firebase")
    claims = id_token.verify_firebase_token(token, _request, audience=PROJECT_ID)
    if not claims or not claims.get("sub"):
        raise ValueError("Token de Firebase inválido")
    claims["uid"] = claims["sub"]
    return claims
