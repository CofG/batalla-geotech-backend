"""Administración de usuarios y cuenta propia (equivale a backend/services/usersService.ts,
repositories/usersRepository.ts y services/accountService.ts). Mismos mensajes que Node."""
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from Reclutamiento.app.core.errors import AppError, handle_db_error
from Reclutamiento.app.core.http import iso, now_utc
from Reclutamiento.app.core.security import verify_password
from Reclutamiento.app.models import (
    Convocatoria,
    DocumentoPostulacion,
    PerfilCandidato,
    Postulacion,
    Usuario,
)
from Reclutamiento.app.repositories.auth_repository import AuthRepository
from Reclutamiento.app.repositories.postulacion_repository import PostulacionRepository
from Reclutamiento.app.schemas.auth import UsuarioSesion
from Reclutamiento.app.services import pruebas_estandar

VALID_ROLES = ("candidate", "company", "admin")
VALID_STATUSES = ("active", "inactive")
STAFF = ("company", "admin")


def _with_stats():
    count = (select(func.count()).select_from(Postulacion)
             .where(Postulacion.candidate_id == Usuario.id).correlate(Usuario).scalar_subquery())
    return (select(Usuario, PerfilCandidato.is_complete, count.label("applications_count"))
            .outerjoin(PerfilCandidato, PerfilCandidato.user_id == Usuario.id))


def _user_record(row) -> dict:
    u, complete, count = row
    data = {
        "id": u.id,
        "email": u.email,
        "fullName": u.full_name,
        "role": u.role if u.role in STAFF else "candidate",
        "status": "inactive" if u.status == "inactive" else "active",
        "authProvider": "google" if u.auth_provider == "google" else "local",
    }
    if u.avatar_url:
        data["avatarUrl"] = u.avatar_url
    data.update({"createdAt": iso(u.created_at), "hasCompleteProfile": bool(complete),
                 "applicationsCount": int(count or 0)})
    return data


def _other_active_staff(db: Session, user_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Usuario).where(
        Usuario.id != user_id, Usuario.status == "active", Usuario.role.in_(STAFF))) or 0


def _record_by_id(db: Session, user_id: str) -> dict:
    row = db.execute(_with_stats().where(Usuario.id == user_id)).first()
    if not row:
        raise AppError(404, "Usuario no encontrado.")
    return _user_record(row)


class UsuarioService:
    @staticmethod
    def list_users(db: Session, search: str | None, role: str | None, status: str | None) -> list[dict]:
        try:
            stmt = _with_stats()
            search = (search or "").strip()
            if search:
                # Igual que Node: [, % y _ se escapan entre corchetes para LIKE de SQL Server.
                escaped = "".join(f"[{c}]" if c in "[%_" else c for c in search)
                pattern = f"%{escaped}%"
                stmt = stmt.where(or_(Usuario.full_name.like(pattern), Usuario.email.like(pattern)))
            if (role or "").strip() in VALID_ROLES:
                stmt = stmt.where(Usuario.role == role.strip())
            if (status or "").strip() in VALID_STATUSES:
                stmt = stmt.where(Usuario.status == status.strip())
            return [_user_record(r) for r in db.execute(stmt.order_by(Usuario.created_at.desc())).all()]
        except Exception as exc:
            raise handle_db_error("listUsers", exc, "No se pudo obtener la lista de usuarios registrados.") from exc

    @staticmethod
    def update_status(db: Session, target_id: str, raw_status, actor: UsuarioSesion) -> dict:
        status = raw_status.strip() if isinstance(raw_status, str) else ""
        if status not in VALID_STATUSES:
            raise AppError(400, 'Estado inválido. Usa "active" o "inactive".')
        if target_id == actor.id and status == "inactive":
            raise AppError(400, "No puedes deshabilitar tu propia cuenta activa.")
        try:
            target = AuthRepository.get_by_id(db, target_id)
            if not target:
                raise AppError(404, "Usuario no encontrado.")
            if status == "inactive" and _other_active_staff(db, target.id) < 1:
                if target.role in STAFF and target.status != "inactive":
                    raise AppError(400, "No puedes deshabilitar la última cuenta administrativa activa del sistema.")
            values = {"status": status, "updated_at": now_utc()}
            if status == "inactive":
                values["token_version"] = Usuario.token_version + 1
            db.execute(update(Usuario).where(Usuario.id == target.id).values(**values))
            db.commit()
            return _record_by_id(db, target_id)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("updateUserStatus", exc, "No se pudo actualizar el estado del usuario.") from exc

    @staticmethod
    def update_role(db: Session, target_id: str, raw_role, actor: UsuarioSesion) -> dict:
        role = raw_role.strip() if isinstance(raw_role, str) else ""
        if role not in VALID_ROLES:
            raise AppError(400, 'Rol inválido. Usa "candidate", "company" o "admin".')
        if target_id == actor.id and role == "candidate":
            raise AppError(400, "No puedes quitar permisos administrativos a tu propia cuenta desde este panel.")
        try:
            target = AuthRepository.get_by_id(db, target_id)
            if not target:
                raise AppError(404, "Usuario no encontrado.")
            demoting = target.role in STAFF and role not in STAFF and target.status != "inactive"
            if demoting and _other_active_staff(db, target.id) < 1:
                raise AppError(400, "No puedes cambiar el rol de la última cuenta administrativa activa del sistema.")
            values = {"role": role, "updated_at": now_utc()}
            if target.role != role and target.id != actor.id:
                values["token_version"] = Usuario.token_version + 1  # cierra sus sesiones abiertas
            db.execute(update(Usuario).where(Usuario.id == target.id).values(**values))
            db.commit()
            return _record_by_id(db, target_id)
        except Exception as exc:
            db.rollback()
            raise handle_db_error("updateUserRole", exc, "No se pudo actualizar el rol del usuario.") from exc

    # ---------- Cuenta propia (derechos ARCO, Ley 29733) ----------

    @staticmethod
    def export_own_data(db: Session, user: UsuarioSesion, profile: dict | None) -> dict:
        try:
            apps = PostulacionRepository.hydrate(
                db, PostulacionRepository.list_applications(db, False, user.id, None, None, None))
            return {
                "exportedAt": iso(now_utc()),
                "account": {"id": user.id, "email": user.email, "fullName": user.full_name, "role": user.role,
                            "authProvider": user.auth_provider, "createdAt": user.created_at},
                "profile": profile,
                "applications": [{
                    "id": a["id"], "vacancyId": a["vacancyId"], "status": a["status"],
                    "submittedAt": a["submittedAt"], "matchScorePercentage": a["matchScorePercentage"],
                    "selfAssessment": a["answers"],
                    "documents": [{"documentName": d.get("documentName"), "fileName": d.get("fileName"),
                                   "status": d.get("status")}
                                  for d in a["candidateProfile"].get("uploadedDocuments") or []],
                    # Las pruebas estándar figuran como rendidas, sin su resultado.
                    "exams": [{"examTitle": s["examTitle"], "totalScore": s["totalScore"], "maxScore": s["maxScore"]}
                              if not pruebas_estandar.es_estandar(s.get("examId")) else {"examTitle": s["examTitle"]}
                              for s in a["examSubmissions"]],
                } for a in apps],
            }
        except Exception as exc:
            raise handle_db_error("exportOwnData", exc, "No se pudieron exportar tus datos.") from exc

    @staticmethod
    def delete_own_account(db: Session, user: UsuarioSesion, payload: dict) -> None:
        if user.role != "candidate":
            raise AppError(403, "Las cuentas de Empresa / TI no se eliminan desde aquí. "
                                "Pide a un administrador que la desactive.")
        try:
            row = AuthRepository.get_by_id(db, user.id)
            if not row:
                raise AppError(404, "Usuario no encontrado.")
            if row.password_hash:
                password = payload.get("password") if isinstance(payload.get("password"), str) else ""
                if not verify_password(password, row.password_hash):
                    raise AppError(401, "La contraseña es incorrecta.")
            else:
                confirmation = payload.get("confirmation") if isinstance(payload.get("confirmation"), str) else ""
                if confirmation.strip().upper() != "ELIMINAR":
                    raise AppError(400, "Escribe ELIMINAR para confirmar la eliminación de tu cuenta.")
            db.execute(update(Convocatoria).where(Convocatoria.created_by_user_id == user.id)
                       .values(created_by_user_id=None))
            db.execute(update(DocumentoPostulacion).where(DocumentoPostulacion.reviewed_by_user_id == user.id)
                       .values(reviewed_by_user_id=None))
            db.execute(delete(Usuario).where(Usuario.id == user.id))
            db.commit()
        except Exception as exc:
            db.rollback()
            raise handle_db_error("deleteOwnAccount", exc, "No se pudo eliminar la cuenta.") from exc


__all__ = ["UsuarioService"]
