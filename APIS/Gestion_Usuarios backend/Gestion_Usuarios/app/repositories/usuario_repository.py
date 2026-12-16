from sqlalchemy.orm import Session

from Gestion_Usuarios.app.models.usuario import Usuario


class UsuarioRepository:
    @staticmethod
    def listar(db: Session, salto: int = 0, limite: int = 100) -> list[Usuario]:
        return db.query(Usuario).order_by(Usuario.username).offset(salto).limit(limite).all()

    @staticmethod
    def obtener_por_id(db: Session, usuario_id: int) -> Usuario | None:
        return db.get(Usuario, usuario_id)

    @staticmethod
    def guardar(db: Session, usuario: Usuario) -> Usuario:
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        return usuario
