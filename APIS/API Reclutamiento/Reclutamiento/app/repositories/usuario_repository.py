"""Datos de usuarios que guarda Reclutamiento: perfil del postulante y códigos de recuperación.

Las cuentas en sí (usuario, contraseña, rol) están en Gestión de Usuarios; aquí todo se
enlaza por user_id = dbo.usuarios.usuario_id.
"""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from Reclutamiento.app.models.postulacion import Postulacion
from Reclutamiento.app.models.token_recuperacion import TokenRecuperacion
from Reclutamiento.app.models.usuario import PerfilCandidato


class UsuarioRepository:
    @staticmethod
    def get_perfil(db: Session, user_id: int) -> PerfilCandidato | None:
        return db.query(PerfilCandidato).filter(PerfilCandidato.user_id == user_id).first()

    @staticmethod
    def get_token_recuperacion(db: Session, token_hash: str) -> TokenRecuperacion | None:
        return db.query(TokenRecuperacion).filter(TokenRecuperacion.token_hash == token_hash).first()

    @staticmethod
    def invalidar_tokens_recuperacion(db: Session, user_id: int, momento: datetime) -> None:
        """Marca como usados los códigos pendientes del usuario (sin hacer commit)."""
        db.query(TokenRecuperacion).filter(
            TokenRecuperacion.user_id == user_id, TokenRecuperacion.used_at.is_(None)
        ).update({TokenRecuperacion.used_at: momento}, synchronize_session=False)

    @staticmethod
    def resumen_candidatos(db: Session, user_ids: list[int]) -> tuple[dict[int, bool], dict[int, int]]:
        """Para el panel de usuarios: si cada uno tiene el perfil completo y cuántas postulaciones tiene."""
        if not user_ids:
            return {}, {}
        perfiles = dict(db.query(PerfilCandidato.user_id, PerfilCandidato.is_complete)
                        .filter(PerfilCandidato.user_id.in_(user_ids)).all())
        postulaciones = dict(db.query(Postulacion.candidate_id, func.count(Postulacion.id))
                             .filter(Postulacion.candidate_id.in_(user_ids))
                             .group_by(Postulacion.candidate_id).all())
        return perfiles, postulaciones

    @staticmethod
    def guardar(db: Session, *objetos) -> None:
        """Agrega/actualiza en una sola transacción y refresca los objetos."""
        db.add_all(objetos)
        db.commit()
        for obj in objetos:
            db.refresh(obj)


__all__ = ["UsuarioRepository"]
