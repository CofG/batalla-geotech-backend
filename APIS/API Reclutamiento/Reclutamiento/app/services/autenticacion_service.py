"""Login, registro y perfil.

Las cuentas (usuario, contraseña, rol) viven solo en Gestión de Usuarios; aquí se piden por
su API (services/gestion_usuarios_client.py). En la BD de Reclutamiento queda solo el perfil
del postulante y los códigos de recuperación, enlazados por dbo.usuarios.usuario_id.
"""
import hashlib
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, urlsplit

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.core import sesion as sesiones
from Reclutamiento.app.core.config import APP_URL, ENTORNO
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.models.token_recuperacion import TokenRecuperacion
from Reclutamiento.app.models.usuario import PerfilCandidato
from Reclutamiento.app.repositories.usuario_repository import UsuarioRepository
from Reclutamiento.app.services import gestion_usuarios_client as gu

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
CREDENCIALES_INVALIDAS = "Credenciales inválidas. Verifica tu correo y contraseña."
SIN_ACCESO = ("Tu cuenta no tiene acceso al sistema de Reclutamiento. "
              "Solicítalo al área de TI / administración de Batalla Geotech.")
MIN_PASSWORD = 8  # mínimo que exige Gestión de Usuarios
MINUTOS_RECUPERACION = 30
MENSAJE_RECUPERACION = (
    "Si el correo electrónico está registrado como postulante, enviamos instrucciones para restablecerla. "
    "El enlace o código expira en 30 minutos."
)


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def usuario_a_dict(u: UsuarioSesion) -> dict:
    """Formato de usuario que espera el frontend."""
    return {
        "id": str(u.id),
        "uid": None,
        "email": u.email,
        "fullName": u.full_name,
        "role": u.role,
        "status": "active",
        "authProvider": "local",
        "avatarUrl": None,
        "tokenVersion": 0,
        "createdAt": u.created_at,
    }


def perfil_a_dict(p: PerfilCandidato) -> dict:
    return {
        "id": p.id,
        "userId": str(p.user_id),
        "firstName": p.first_name,
        "lastName": p.last_name,
        "email": p.email,
        "phone": p.phone,
        "gender": p.gender or "Preferir no decir",
        "birthDate": p.birth_date,
        "cityResidence": p.city_residence,
        "disabilityDeclaration": p.disability_declaration or "Sin discapacidad",
        "disabilityDetails": p.disability_details or None,
        "isComplete": p.is_complete,
    }


def separar_nombre(nombre: str) -> tuple[str, str]:
    partes = nombre.split()
    return (partes[0], " ".join(partes[1:])) if partes else ("", "")


def validar_mayor_de_edad(valor: str) -> str | None:
    valor = (valor or "").strip()
    if not valor:
        return "Debes ingresar tu fecha de nacimiento."
    try:
        nacimiento = date.fromisoformat(valor) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor) else None
    except ValueError:
        nacimiento = None
    if not nacimiento:
        return "Ingresa una fecha de nacimiento válida."
    if valor < "1940-01-01":
        return "Ingresa una fecha de nacimiento válida (desde 1940-01-01)."
    hoy = date.today()
    edad = hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))
    if edad < 18:
        return "Debes ser mayor de 18 años para postular"
    return None


def generar_username(email: str, existentes: set[str]) -> str:
    """Gestión de Usuarios exige un username único de 3 a 50 caracteres; se deriva del correo."""
    base = re.sub(r"[^a-z0-9._-]", "", email.split("@")[0].lower())[:44] or "candidato"
    base = base if len(base) >= 3 else f"{base}_pos"
    nombre, n = base, 1
    while nombre in existentes:
        n += 1
        nombre = f"{base}{n}"
    return nombre


class AutenticacionService:
    @staticmethod
    def registrar_candidato(db: Session, email: str, password: str, full_name: str | None) -> tuple[str, int, UsuarioSesion]:
        """Crea la cuenta en Gestión de Usuarios con el rol Candidato de RECLUTAMIENTO y su perfil aquí."""
        email = email.strip().lower()
        nombre = (full_name or "").strip()
        if not EMAIL_RE.match(email):
            raise HTTPException(400, "Ingresa un correo electrónico válido.")
        if len(password) < MIN_PASSWORD:
            raise HTTPException(400, f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.")

        usuarios = gu.listar_usuarios()
        if any((u.get("email") or "").lower() == email for u in usuarios):
            raise HTTPException(409, "Este correo ya está registrado. Inicia sesión con tu cuenta.")

        ids = gu.ids_reclutamiento()
        username = generar_username(email, {u["username"].lower() for u in usuarios})
        nombre_gu = nombre if len(nombre) >= 2 else email.split("@")[0].ljust(2, "_")
        creado = gu.crear_usuario(username, nombre_gu[:150], email, password)
        gu.asignar_rol(creado["usuario_id"], ids.rol_candidato)

        nombres, apellidos = separar_nombre(nombre)
        UsuarioRepository.guardar(db, PerfilCandidato(
            id=str(uuid.uuid4()), user_id=creado["usuario_id"], first_name=nombres, last_name=apellidos, email=email,
        ))
        return AutenticacionService.iniciar_sesion(db, email, password)

    @staticmethod
    def iniciar_sesion(db: Session, identificador: str, password: str) -> tuple[str, int, UsuarioSesion]:
        """Valida en Gestión de Usuarios (correo o username). Devuelve (JWT de Batalla, segundos de vigencia, usuario)."""
        identificador = identificador.strip()
        if not identificador or not password:
            raise HTTPException(400, "Ingresa tu correo electrónico y contraseña.")
        datos = gu.iniciar_sesion(identificador, password)
        if not datos:
            raise HTTPException(401, CREDENCIALES_INVALIDAS)
        token = datos["access_token"]
        usuario = sesiones.resolver(token, fresco=True)
        if not usuario:
            raise HTTPException(403, SIN_ACCESO)
        return token, int(datos.get("expires_in") or 0), usuario

    @staticmethod
    def obtener_perfil(db: Session, user_id: int) -> dict | None:
        perfil = UsuarioRepository.get_perfil(db, user_id)
        return perfil_a_dict(perfil) if perfil else None

    @staticmethod
    def guardar_perfil(db: Session, usuario: UsuarioSesion, datos) -> dict:
        nombres, apellidos = datos.firstName.strip(), datos.lastName.strip()
        telefono, ciudad = datos.phone.strip(), datos.cityResidence.strip()
        nacimiento = datos.birthDate.strip()
        declaracion = datos.disabilityDeclaration or "Sin discapacidad"
        con_discapacidad = declaracion == "Con discapacidad declarada"
        detalles = ((datos.disabilityDetails or "").strip() or None) if con_discapacidad else None

        if not all([nombres, apellidos, telefono, datos.gender, nacimiento, ciudad]) or (con_discapacidad and not detalles):
            raise HTTPException(400, "Por favor especifica los detalles o ajustes razonables requeridos."
                                if con_discapacidad and not detalles else "Completa todos los campos obligatorios de tu perfil.")
        error_edad = validar_mayor_de_edad(nacimiento)
        if error_edad:
            raise HTTPException(400, error_edad)

        perfil = UsuarioRepository.get_perfil(db, usuario.id) or PerfilCandidato(
            id=str(uuid.uuid4()), user_id=usuario.id, email=usuario.email
        )
        perfil.first_name, perfil.last_name, perfil.phone = nombres, apellidos, telefono
        perfil.gender, perfil.birth_date, perfil.city_residence = datos.gender, nacimiento, ciudad
        perfil.disability_declaration, perfil.disability_details = declaracion, detalles
        perfil.is_complete, perfil.updated_at = True, ahora()
        UsuarioRepository.guardar(db, perfil)

        # El nombre de la cuenta vive en Gestión de Usuarios: se mantiene igual al del perfil.
        nombre_completo = f"{nombres} {apellidos}".strip()[:150]
        if nombre_completo != usuario.full_name:
            try:
                gu.actualizar_usuario(usuario.id, nombre=nombre_completo)
                sesiones.olvidar(usuario.token)
            except HTTPException as exc:  # el perfil ya quedó guardado; el nombre se puede sincronizar luego
                print(f"[perfil] No se pudo actualizar el nombre en Gestión de Usuarios: {exc.detail}")
        return perfil_a_dict(perfil)

    @staticmethod
    def solicitar_recuperacion(db: Session, email: str, origen: str | None) -> dict:
        email = (email or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise HTTPException(400, "Ingresa un correo electrónico válido.")

        usuario = gu.buscar_por_email(email)
        # Mismo mensaje exista o no la cuenta, para no revelar qué correos están registrados.
        # Solo candidatos: el personal (Administrador) cambia su contraseña en Gestión de Usuarios.
        if (not usuario or not usuario.get("activo")
                or gu.rol_id_en_reclutamiento(usuario["usuario_id"]) != gu.ids_reclutamiento().rol_candidato):
            return {"message": MENSAJE_RECUPERACION}

        codigo = secrets.token_urlsafe(24)
        momento = ahora()
        UsuarioRepository.invalidar_tokens_recuperacion(db, usuario["usuario_id"], momento)
        UsuarioRepository.guardar(db, TokenRecuperacion(
            id=str(uuid.uuid4()), user_id=usuario["usuario_id"], token_hash=hash_codigo(codigo),
            expires_at=momento + timedelta(minutes=MINUTOS_RECUPERACION),
        ))

        if ENTORNO != "desarrollo":
            return {"message": MENSAJE_RECUPERACION}  # aquí irá el envío por correo
        enlace = f"{(origen or APP_URL).rstrip('/')}/?resetToken={quote(codigo)}"
        print(f"[recuperacion] (desarrollo) código para {email}: {codigo} | enlace: {enlace}")
        return {"message": MENSAJE_RECUPERACION, "devResetToken": codigo,
                "devResetUrl": enlace, "expiresInMinutes": MINUTOS_RECUPERACION}

    @staticmethod
    def restablecer_contrasena(db: Session, token: str, nueva: str) -> dict:
        codigo = extraer_codigo(token)
        if not codigo:
            raise HTTPException(400, "Ingresa el código o enlace de recuperación.")
        if len(nueva) < MIN_PASSWORD:
            raise HTTPException(400, f"La nueva contraseña debe tener al menos {MIN_PASSWORD} caracteres.")

        registro = UsuarioRepository.get_token_recuperacion(db, hash_codigo(codigo))
        if not registro or registro.used_at:
            raise HTTPException(400, "El enlace o código de recuperación no es válido o ya fue utilizado.")
        if registro.expires_at < ahora():
            raise HTTPException(400, "El enlace o código de recuperación ha expirado. Solicita uno nuevo.")

        # La contraseña se cambia en Gestión de Usuarios (la guarda con bcrypt).
        gu.actualizar_usuario(registro.user_id, password=nueva)
        UsuarioRepository.invalidar_tokens_recuperacion(db, registro.user_id, ahora())
        db.commit()
        return {"message": "Tu contraseña ha sido actualizada correctamente. Ya puedes iniciar sesión con tu nueva contraseña."}


def hash_codigo(codigo: str) -> str:
    return hashlib.sha256(codigo.encode("utf-8")).hexdigest()


def extraer_codigo(valor: str) -> str:
    """Acepta el código solo o el enlace completo (…?resetToken=XXXX)."""
    valor = (valor or "").strip()
    if "resetToken=" in valor:
        return (parse_qs(urlsplit(valor).query).get("resetToken") or [""])[0].strip()
    return valor


__all__ = ["AutenticacionService", "usuario_a_dict"]
