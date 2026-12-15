from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from Reclutamiento.app.core.http import now_utc
from Reclutamiento.app.models import PerfilCandidato, TokenRecuperacion, Usuario


class AuthRepository:
    @staticmethod
    def get_by_id(db: Session, user_id: str) -> Usuario | None:
        return db.get(Usuario, user_id)

    @staticmethod
    def get_by_uid(db: Session, uid: str) -> Usuario | None:
        return db.scalars(select(Usuario).where(Usuario.uid == uid)).first()

    @staticmethod
    def get_by_email(db: Session, email: str) -> Usuario | None:
        return db.scalars(select(Usuario).where(Usuario.email == email)).first()

    @staticmethod
    def has_any_staff(db: Session) -> bool:
        return db.scalars(select(Usuario.id).where(Usuario.role.in_(["company", "admin"])).limit(1)).first() is not None

    @staticmethod
    def create_user(db: Session, **values) -> Usuario:
        user = Usuario(**values)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def create_candidate_with_profile(db: Session, user_values: dict, profile_values: dict) -> Usuario:
        user = Usuario(**user_values)
        db.add(user)
        db.flush()  # el usuario debe existir antes que su perfil
        db.add(PerfilCandidato(**profile_values))
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def update_user(db: Session, user: Usuario, **values) -> Usuario:
        for key, value in values.items():
            setattr(user, key, value)
        user.updated_at = now_utc()
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def upsert_google_user_by_uid(db: Session, insert_values: dict, update_values: dict) -> Usuario:
        existing = db.scalars(
            select(Usuario).where(Usuario.uid == insert_values["uid"]).with_for_update()
        ).first()
        if existing:
            for key, value in update_values.items():
                setattr(existing, key, value)
            existing.updated_at = now_utc()
            user = existing
        else:
            user = Usuario(**insert_values)
            db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def ensure_profile_exists(db: Session, values: dict) -> None:
        existing = db.scalars(
            select(PerfilCandidato.id)
            .where(or_(PerfilCandidato.user_id == values["user_id"], PerfilCandidato.id == values["id"]))
            .with_for_update()
        ).first()
        if not existing:
            db.add(PerfilCandidato(**values))
        db.commit()

    @staticmethod
    def get_profile(db: Session, user_id: str) -> PerfilCandidato | None:
        return db.scalars(select(PerfilCandidato).where(PerfilCandidato.user_id == user_id)).first()

    @staticmethod
    def upsert_profile_and_sync_name(
        db: Session, user_id: str, insert_values: dict, update_values: dict, new_full_name: str | None
    ) -> PerfilCandidato:
        profile = db.scalars(
            select(PerfilCandidato).where(PerfilCandidato.user_id == user_id).with_for_update()
        ).first()
        if profile:
            for key, value in update_values.items():
                setattr(profile, key, value)
        else:
            profile = PerfilCandidato(**insert_values)
            db.add(profile)
        if new_full_name:
            db.execute(update(Usuario).where(Usuario.id == user_id)
                       .values(full_name=new_full_name, updated_at=now_utc()))
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def replace_reset_token(db: Session, user_id: str, token_id: str, token_hash: str, expires_at: datetime) -> None:
        db.execute(update(TokenRecuperacion)
                   .where(TokenRecuperacion.user_id == user_id, TokenRecuperacion.used_at.is_(None))
                   .values(used_at=now_utc()))
        db.add(TokenRecuperacion(id=token_id, user_id=user_id, token_hash=token_hash, expires_at=expires_at))
        db.commit()

    @staticmethod
    def get_reset_token(db: Session, token_hash: str) -> TokenRecuperacion | None:
        return db.scalars(select(TokenRecuperacion).where(TokenRecuperacion.token_hash == token_hash)).first()

    @staticmethod
    def bump_token_version(db: Session, user_id: str) -> None:
        """Invalida todas las sesiones activas del usuario."""
        db.execute(update(Usuario).where(Usuario.id == user_id)
                   .values(token_version=Usuario.token_version + 1, updated_at=now_utc()))
        db.commit()

    @staticmethod
    def update_password_and_bump(db: Session, user_id: str, password_hash: str) -> Usuario:
        db.execute(update(Usuario).where(Usuario.id == user_id).values(
            password_hash=password_hash, token_version=Usuario.token_version + 1, updated_at=now_utc()))
        db.commit()
        user = db.get(Usuario, user_id)
        db.refresh(user)
        return user

    @staticmethod
    def apply_password_reset(db: Session, user_id: str, password_hash: str) -> None:
        now = now_utc()
        db.execute(update(Usuario).where(Usuario.id == user_id).values(
            password_hash=password_hash, token_version=Usuario.token_version + 1, updated_at=now))
        db.execute(update(TokenRecuperacion)
                   .where(TokenRecuperacion.user_id == user_id, TokenRecuperacion.used_at.is_(None))
                   .values(used_at=now))
        db.commit()


__all__ = ["AuthRepository"]
