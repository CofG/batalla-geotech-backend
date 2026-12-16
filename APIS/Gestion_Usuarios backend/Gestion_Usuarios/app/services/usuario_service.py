from fastapi import HTTPException
from sqlalchemy.orm import Session

from Gestion_Usuarios.app.core.security import hash_password
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.repositories.usuario_repository import UsuarioRepository


class UsuarioService:
    @staticmethod
    def listar(db: Session, salto: int = 0, limite: int = 100) -> list[Usuario]:
        return UsuarioRepository.listar(db, salto, min(limite, 200))

    @staticmethod
    def obtener(db: Session, usuario_id: int) -> Usuario:
        usuario = UsuarioRepository.obtener_por_id(db, usuario_id)
        if not usuario:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        return usuario

    @staticmethod
    def crear(db: Session, datos) -> Usuario:
        usuario = Usuario(
            username=datos.username.strip(), nombre=datos.nombre.strip(),
            email=datos.email.strip().lower(), password_hash=hash_password(datos.password), activo=datos.activo,
        )
        try:
            return UsuarioRepository.guardar(db, usuario)
        except Exception:
            db.rollback()
            raise HTTPException(status_code=409, detail="El username o email ya existe")
