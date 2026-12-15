"""Contraseñas y sesiones, compatibles byte a byte con backend/utils/password.ts.

Así una sesión iniciada en Node sirve en FastAPI (y al revés) mientras conviven,
y las contraseñas ya guardadas siguen funcionando.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from Reclutamiento.app.core import config  # noqa: F401  (carga el .env antes de leer SESSION_SECRET)

SESSION_COOKIE_NAME = "bg_session"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 días

# Node le pasa a FastAPI su SESSION_SECRET (también el temporal) al iniciarla.
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "").strip() or secrets.token_hex(32)

# Parámetros por defecto de crypto.scryptSync en Node.
_SCRYPT = {"n": 16384, "r": 8, "p": 1, "dklen": 64, "maxmem": 64 * 1024 * 1024}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)  # Node usa el texto hex como sal
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), **_SCRYPT)
    return f"{salt}:{derived.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash or ":" not in stored_hash:
        return False
    salt, key_hex = stored_hash.split(":", 1)
    if not salt or not key_hex:
        return False
    try:
        derived = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), **_SCRYPT)
        return hmac.compare_digest(derived, bytes.fromhex(key_hex))
    except (ValueError, MemoryError):
        return False


def safe_equal(a: str, b: str) -> bool:
    """Comparación en tiempo constante (evita ataques por tiempo de respuesta)."""
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


def generate_reset_token() -> str:
    return _b64url(secrets.token_bytes(24))


def hash_reset_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sign(encoded: str) -> str:
    return _b64url(hmac.new(SESSION_SECRET.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest())


def sign_session_token(user_id: str, role: str, email: str, token_version: int = 0) -> str:
    payload = {
        "userId": user_id,
        "role": role,
        "email": email,
        "tokenVersion": token_version or 0,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    encoded = _b64url(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return f"{encoded}.{_sign(encoded)}"


def verify_session_token(token: str) -> dict | None:
    parts = token.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    encoded, signature = parts
    try:
        if not hmac.compare_digest(signature.encode(), _sign(encoded).encode()):
            return None
        data = json.loads(_b64url_decode(encoded).decode("utf-8"))
        if not data.get("userId") or not data.get("role") or not data.get("exp"):
            return None
        if data["exp"] < int(time.time()):
            return None
        return data
    except (ValueError, json.JSONDecodeError):
        return None
