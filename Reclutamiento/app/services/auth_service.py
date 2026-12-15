"""Registro, inicio de sesión, Google, recuperación de contraseña y perfil del postulante.

Misma lógica y mismos mensajes que backend/services/authService.ts.
"""
import logging
import re
import uuid
from datetime import date, timedelta
from urllib.parse import parse_qs, quote, urlparse

from sqlalchemy.orm import Session

from Reclutamiento.app.core import config
from Reclutamiento.app.core.errors import AppError, handle_db_error
from Reclutamiento.app.core.firebase import verify_id_token
from Reclutamiento.app.core.http import now_utc
from Reclutamiento.app.core.security import (
    generate_reset_token,
    hash_password,
    hash_reset_token,
    safe_equal,
    verify_password,
)
from Reclutamiento.app.repositories.auth_repository import AuthRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion, perfil_salida
from Reclutamiento.app.services import gestion_usuarios_service
from Reclutamiento.app.services.email_service import send_password_reset_email

log = logging.getLogger("reclutamiento")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
ACCOUNT_DISABLED_MESSAGE = (
    "Tu cuenta está deshabilitada. Contacta al área de RR. HH. / administración de Batalla Geotech."
)
RESET_TOKEN_TTL = timedelta(minutes=30)
GENERIC_FORGOT_MESSAGE = (
    "Si el correo electrónico está registrado con contraseña, enviamos instrucciones para "
    "restablecerla. El enlace o código expira en 30 minutos."
)
DISABILITY_DECLARED = "Con discapacidad declarada"


def validate_new_password(password: str, label: str = "La contraseña") -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(400, f"{label} debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AppError(400, f"{label} no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
    if not re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]", password) or not re.search(r"\d", password):
        raise AppError(400, f"{label} debe incluir al menos una letra y un número.")


def validate_adult_birth_date(raw: str, today: date | None = None) -> str | None:
    """Igual a shared/validators/ageValidation.ts: mayor de 18, desde 1940-01-01."""
    value = (raw or "").strip()
    if not value:
        return "Debes ingresar tu fecha de nacimiento."
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
    if not m:
        return "Ingresa una fecha de nacimiento válida."
    try:
        date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return "Ingresa una fecha de nacimiento válida."
    if value < "1940-01-01":
        return "Ingresa una fecha de nacimiento válida (desde 1940-01-01)."
    today = today or date.today()
    try:
        max_birth = today.replace(year=today.year - 18)
    except ValueError:  # 29 de febrero en año no bisiesto
        max_birth = today.replace(year=today.year - 18, day=28)
    if value > max_birth.isoformat():
        return "Debes ser mayor de 18 años para postular"
    return None


def _normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _split_full_name(full_name: str) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", (full_name or "").strip())
    if not clean:
        return "", ""
    parts = clean.split(" ")
    return parts[0], " ".join(parts[1:])


def _public_app_url() -> str:
    url = (config.env("APP_URL") or "").rstrip("/")
    if re.match(r"^https?://", url):
        return url
    return f"http://localhost:{config.env('PORT', '3000')}"


def _extract_raw_token(value: str) -> str:
    trimmed = (value or "").strip()
    if "resetToken=" in trimmed:
        try:
            query = urlparse(trimmed if trimmed.startswith("http") else f"http://localhost{trimmed if trimmed.startswith('/') else '/' + trimmed}").query
            return (parse_qs(query).get("resetToken", [""])[0]).strip()
        except ValueError:
            pass
    return trimmed


def _empty_profile(user_id: str, email: str, first: str, last: str) -> dict:
    return dict(id=str(uuid.uuid4()), user_id=user_id, first_name=first, last_name=last, email=email,
                phone="", gender="Preferir no decir", birth_date="", city_residence="",
                disability_declaration="Sin discapacidad", disability_details=None, is_complete=False)


def _env_admin() -> tuple[str | None, str | None]:
    email = config.env("ADMIN_EMAIL")
    password = config.env("ADMIN_PASSWORD")
    return (email.lower() if email else None), password


class AuthService:
    @staticmethod
    def has_staff_account(db: Session) -> bool:
        email, password = _env_admin()
        if email and password:
            return True
        try:
            return AuthRepository.has_any_staff(db)
        except Exception as exc:
            raise handle_db_error("hasStaffAccount", exc, "No se pudo consultar la configuración de cuentas.")

    @staticmethod
    def register_candidate(db: Session, email: str, password: str, full_name: str) -> UsuarioSesion:
        email = _normalize_email(email)
        raw_name = (full_name or "").strip()
        if not email or not EMAIL_RE.match(email):
            raise AppError(400, "Ingresa un correo electrónico válido.")
        if len(email) > 254:
            raise AppError(400, "El correo electrónico es demasiado largo.")
        validate_new_password(password)
        try:
            if AuthRepository.get_by_email(db, email):
                raise AppError(409, "Este correo ya está registrado. Inicia sesión con tu cuenta.")
            user_id = str(uuid.uuid4())
            first, last = _split_full_name(raw_name)
            user = AuthRepository.create_candidate_with_profile(
                db,
                dict(id=user_id, email=email, password_hash=hash_password(password),
                     full_name=(raw_name or email.split("@")[0])[:120], role="candidate",
                     status="active", auth_provider="local"),
                _empty_profile(user_id, email, first, last),
            )
            return UsuarioSesion.from_model(user)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("registerCandidate", exc, "No se pudo completar el registro de la cuenta.")

    @staticmethod
    def login_with_password(db: Session, email: str, password: str) -> UsuarioSesion:
        email = _normalize_email(email)
        if not email or not password:
            raise AppError(400, "Ingresa tu correo electrónico y contraseña.")
        try:
            admin_email, admin_password = _env_admin()
            if admin_email and admin_password and email == admin_email and safe_equal(password, admin_password):
                existing = AuthRepository.get_by_email(db, admin_email)
                if existing:
                    if existing.status == "inactive":
                        raise AppError(403, ACCOUNT_DISABLED_MESSAGE)
                    if existing.role != "admin":
                        existing = AuthRepository.update_user(db, existing, role="admin")
                    return UsuarioSesion.from_model(existing)
                company = config.env("VITE_COMPANY_NAME", "BATALLA GEOTECH")
                created = AuthRepository.create_user(
                    db, id=str(uuid.uuid4()), email=admin_email, password_hash=hash_password(admin_password),
                    full_name=f"Administrador ({company})", role="admin", status="active", auth_provider="local")
                return UsuarioSesion.from_model(created)

            user = AuthRepository.get_by_email(db, email)
            local_ok = bool(user and user.password_hash and verify_password(password, user.password_hash))
            if not local_ok:
                # Personal de la empresa: login con Gestión de Usuarios (solo si está configurada).
                staff = gestion_usuarios_service.staff_login(db, email, password)
                if staff:
                    return staff
            if not user:
                raise AppError(401, "Credenciales inválidas. Verifica tu correo y contraseña.")
            if not user.password_hash:
                if user.auth_provider == gestion_usuarios_service.PROVIDER:
                    raise AppError(401, "Credenciales inválidas. Verifica tu correo y contraseña.")
                raise AppError(401, "Esta cuenta usa inicio de sesión con Google. Utiliza el botón de Google.")
            if not local_ok:
                raise AppError(401, "Credenciales inválidas. Verifica tu correo y contraseña.")
            if user.status == "inactive":
                raise AppError(403, ACCOUNT_DISABLED_MESSAGE)
            return UsuarioSesion.from_model(user)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("loginWithPassword", exc, "Error al iniciar sesión.")

    @staticmethod
    def login_with_firebase(db: Session, id_token: object) -> UsuarioSesion:
        if not id_token or not isinstance(id_token, str):
            raise AppError(400, "Token de autenticación no proporcionado.")
        try:
            decoded = verify_id_token(id_token)
        except Exception:
            raise AppError(401, "La sesión de Google no es válida o expiró.")
        if not decoded.get("uid") or not decoded.get("email"):
            raise AppError(401, "No se pudo obtener el correo verificado de Google.")

        email = _normalize_email(decoded["email"])
        full_name = (decoded.get("name") or "").strip() or email.split("@")[0]
        avatar_url = decoded.get("picture")
        verified = bool(decoded.get("email_verified"))
        admin_email, _ = _env_admin()
        is_env_admin = bool(admin_email and email == admin_email and verified)
        uid = decoded["uid"]

        try:
            by_email = AuthRepository.get_by_email(db, email)
            if by_email and by_email.status == "inactive":
                raise AppError(403, ACCOUNT_DISABLED_MESSAGE)
            # Vincular Google a una cuenta existente solo si Google confirma que el correo es suyo.
            if by_email and by_email.uid != uid and not verified:
                raise AppError(403, "Tu correo de Google no está verificado. Inicia sesión con tu contraseña.")

            if by_email and by_email.uid != uid:
                role = "admin" if is_env_admin else (by_email.role if by_email.role in ("admin", "company") else "candidate")
                user = AuthRepository.update_user(
                    db, by_email, uid=uid, auth_provider="google", avatar_url=avatar_url or by_email.avatar_url,
                    role=role, email_verified_at=now_utc() if verified else by_email.email_verified_at)
            else:
                user = AuthRepository.upsert_google_user_by_uid(
                    db,
                    dict(id=by_email.id if by_email else str(uuid.uuid4()), uid=uid, email=email,
                         full_name=full_name, role="admin" if is_env_admin else "candidate", status="active",
                         auth_provider="google", avatar_url=avatar_url,
                         email_verified_at=now_utc() if verified else None),
                    dict(email=email, full_name=full_name, avatar_url=avatar_url,
                         email_verified_at=now_utc() if verified else None),
                )

            if user.role == "candidate":
                first, last = _split_full_name(user.full_name)
                AuthRepository.ensure_profile_exists(db, _empty_profile(user.id, user.email, first, last))
            return UsuarioSesion.from_model(user)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("loginWithFirebaseIdToken", exc, "No se pudo validar tu cuenta con Google.")

    @staticmethod
    def setup_initial_admin(db: Session, email: str, password: str, full_name: str) -> UsuarioSesion:
        if AuthService.has_staff_account(db):
            raise AppError(409, "Ya existe una cuenta de Empresa / TI configurada.")
        email = _normalize_email(email)
        company = config.env("VITE_COMPANY_NAME", "BATALLA GEOTECH")
        full_name = (full_name or "").strip() or f"Equipo RR. HH. ({company})"
        if not email or not EMAIL_RE.match(email):
            raise AppError(400, "Ingresa un correo corporativo válido.")
        validate_new_password(password, "La contraseña de administrador")
        try:
            if AuthRepository.get_by_email(db, email):
                raise AppError(409, "Ese correo ya está en uso.")
            created = AuthRepository.create_user(
                db, id=str(uuid.uuid4()), email=email, password_hash=hash_password(password),
                full_name=full_name, role="admin", status="active", auth_provider="local")
            return UsuarioSesion.from_model(created)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("setupInitialAdmin", exc, "No se pudo configurar la cuenta administradora.")

    @staticmethod
    def get_profile(db: Session, user_id: str) -> dict | None:
        try:
            return perfil_salida(AuthRepository.get_profile(db, user_id))
        except Exception as exc:
            raise handle_db_error("getCandidateProfile", exc, "No se pudo cargar tu perfil.")

    @staticmethod
    def save_profile(db: Session, user: UsuarioSesion, data: dict) -> dict:
        def s(key: str) -> str:
            v = data.get(key)
            return v.strip() if isinstance(v, str) else ""

        first, last, phone = s("firstName"), s("lastName"), s("phone")
        gender = s("gender") or "Preferir no decir"
        birth, city = s("birthDate"), s("cityResidence")
        declaration = s("disabilityDeclaration") or "Sin discapacidad"
        details = (s("disabilityDetails") or None) if declaration == DISABILITY_DECLARED else None

        complete = all([first, last, phone, gender, birth, city, declaration]) and (
            declaration != DISABILITY_DECLARED or details)
        if not complete:
            raise AppError(400, "Por favor especifica los detalles o ajustes razonables requeridos."
                           if declaration == DISABILITY_DECLARED and not details
                           else "Completa todos los campos obligatorios de tu perfil.")
        if (len(first) > 80 or len(last) > 80 or len(phone) > 30 or len(city) > 120 or len(birth) > 10
                or len(details or "") > 1000):
            raise AppError(400, "Uno de los campos del perfil supera el largo permitido.")
        age_error = validate_adult_birth_date(birth)
        if age_error:
            raise AppError(400, age_error)

        values = dict(first_name=first, last_name=last, phone=phone, gender=gender, birth_date=birth,
                      city_residence=city, disability_declaration=declaration, disability_details=details,
                      is_complete=True, updated_at=now_utc())
        full_name = f"{first} {last}".strip()
        try:
            saved = AuthRepository.upsert_profile_and_sync_name(
                db, user.id,
                insert_values=dict(id=str(uuid.uuid4()), user_id=user.id, email=user.email, **values),
                update_values=values,
                new_full_name=full_name if full_name and full_name != user.full_name else None,
            )
            return perfil_salida(saved)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("saveCandidateProfile", exc, "No se pudo guardar tu perfil de candidato.")

    @staticmethod
    def request_password_reset(db: Session, raw_email: str) -> dict:
        email = _normalize_email(raw_email)
        if not email or not EMAIL_RE.match(email):
            raise AppError(400, "Ingresa un correo electrónico válido.")
        try:
            user = AuthRepository.get_by_email(db, email)
            if not user or not user.password_hash or user.status == "inactive":
                return {"message": GENERIC_FORGOT_MESSAGE}
            raw = generate_reset_token()
            AuthRepository.replace_reset_token(db, user.id, str(uuid.uuid4()), hash_reset_token(raw),
                                               now_utc() + RESET_TOKEN_TTL)
            reset_url = f"{_public_app_url()}/?resetToken={quote(raw, safe='')}"
            # El código NUNCA se devuelve en la respuesta HTTP: solo viaja por correo.
            sent = send_password_reset_email(user.email, reset_url, raw)
            if not sent and not config.IS_PRODUCTION and config.env("DEV_PRINT_RESET_TOKEN") == "true":
                log.info("[password-reset][solo-desarrollo] Enlace para %s: %s", email, reset_url)
            return {"message": GENERIC_FORGOT_MESSAGE}
        except Exception as exc:
            db.rollback()
            raise handle_db_error("requestPasswordReset", exc, "No se pudo procesar la solicitud de recuperación.")

    @staticmethod
    def reset_password(db: Session, token: str, new_password: str) -> dict:
        raw = _extract_raw_token(token)
        if not raw:
            raise AppError(400, "Ingresa el código o enlace de recuperación.")
        validate_new_password(new_password, "La nueva contraseña")
        try:
            row = AuthRepository.get_reset_token(db, hash_reset_token(raw))
            if not row or row.used_at:
                raise AppError(400, "El enlace o código de recuperación no es válido o ya fue utilizado.")
            if row.expires_at < now_utc():
                raise AppError(400, "El enlace o código de recuperación ha expirado. Solicita uno nuevo.")
            AuthRepository.apply_password_reset(db, row.user_id, hash_password(new_password))
            return {"message": "Tu contraseña ha sido actualizada correctamente. "
                               "Ya puedes iniciar sesión con tu nueva contraseña."}
        except Exception as exc:
            db.rollback()
            raise handle_db_error("resetPasswordWithToken", exc, "No se pudo restablecer la contraseña.")

    @staticmethod
    def change_password(db: Session, user: UsuarioSesion, current: str, new: str) -> UsuarioSesion:
        try:
            row = AuthRepository.get_by_id(db, user.id)
            if not row:
                raise AppError(404, "Usuario no encontrado.")
            if not row.password_hash:
                raise AppError(400, "Tu cuenta usa Google para iniciar sesión y no tiene contraseña.")
            if not verify_password(current, row.password_hash):
                raise AppError(401, "La contraseña actual es incorrecta.")
            if current == new:
                raise AppError(400, "La nueva contraseña debe ser distinta a la actual.")
            validate_new_password(new, "La nueva contraseña")
            updated = AuthRepository.update_password_and_bump(db, user.id, hash_password(new))
            return user.model_copy(update={"token_version": updated.token_version or 0})
        except Exception as exc:
            db.rollback()
            raise handle_db_error("changeOwnPassword", exc, "No se pudo cambiar la contraseña.")

    @staticmethod
    def logout_everywhere(db: Session, user: UsuarioSesion) -> None:
        try:
            AuthRepository.bump_token_version(db, user.id)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("logoutEverywhere", exc, "No se pudo cerrar la sesión.")


__all__ = ["AuthService", "validate_new_password", "validate_adult_birth_date"]
