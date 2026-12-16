from sqlalchemy.orm import Session

from Gestion_Usuarios.app.models.rol import Rol


class RolRepository:
    @staticmethod
    def listar_por_sistema(db: Session, sistema_id: int) -> list[Rol]:
        return db.query(Rol).filter(Rol.sistema_id == sistema_id).order_by(Rol.nombre).all()

    @staticmethod
    def obtener_por_id(db: Session, rol_id: int) -> Rol | None:
        return db.get(Rol, rol_id)

    @staticmethod
    def guardar(db: Session, rol: Rol) -> Rol:
        db.add(rol)
        db.commit()
        db.refresh(rol)
        return rol
