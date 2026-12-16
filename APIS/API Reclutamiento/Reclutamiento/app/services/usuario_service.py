"""Panel de usuarios del administrador (/api/users).

Muestra los usuarios que tienen rol en el sistema RECLUTAMIENTO de Gestión de Usuarios.
Todos los cambios se hacen a través de esa API (con la cuenta de servicio):
- Estado: activa/desactiva la cuenta de un Candidato. Las cuentas de Administrador no se
  desactivan desde aquí, porque desactivarlas en Gestión de Usuarios les quitaría el acceso
  a todos los sistemas de la empresa.
- Rol: cambia entre Candidato y Administrador dentro de RECLUTAMIENTO.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.repositories.usuario_repository import UsuarioRepository
from Reclutamiento.app.services import gestion_usuarios_client as gu

ROLES = ("candidate", "company", "admin")  # el frontend aún envía "company"; aquí equivale a "admin"
ESTADOS = ("active", "inactive")


def _usuarios_reclutamiento(db: Session) -> list[dict]:
    ids = gu.ids_reclutamiento()
    roles = {ids.rol_administrador: "admin", ids.rol_candidato: "candidate"}
    rol_de = {a["usuario_id"]: roles.get(a["rol_id"]) for a in gu.listar_asignaciones() if a["sistema_id"] == ids.sistema_id}
    usuarios = [u for u in gu.listar_usuarios() if rol_de.get(u["usuario_id"])]
    perfiles, postulaciones = UsuarioRepository.resumen_candidatos(db, [u["usuario_id"] for u in usuarios])
    return [{
        "id": str(u["usuario_id"]), "email": u["email"], "fullName": u["nombre"],
        "role": rol_de[u["usuario_id"]], "status": "active" if u["activo"] else "inactive",
        "authProvider": "local", "createdAt": str(u.get("created_at") or ""),
        "hasCompleteProfile": bool(perfiles.get(u["usuario_id"])),
        "applicationsCount": int(postulaciones.get(u["usuario_id"], 0)),
    } for u in usuarios]


def _buscar(db: Session, user_id: str) -> dict:
    objetivo = next((u for u in _usuarios_reclutamiento(db) if u["id"] == user_id), None)
    if not objetivo:
        raise HTTPException(404, "Usuario no encontrado.")
    return objetivo


class UsuarioService:
    @staticmethod
    def listar(db: Session, buscar: str | None, rol: str | None, estado: str | None) -> list[dict]:
        usuarios = _usuarios_reclutamiento(db)
        buscar = (buscar or "").strip().lower()
        if buscar:
            usuarios = [u for u in usuarios if buscar in u["fullName"].lower() or buscar in u["email"].lower()]
        if rol in ROLES:
            rol = "admin" if rol == "company" else rol
            usuarios = [u for u in usuarios if u["role"] == rol]
        if estado in ESTADOS:
            usuarios = [u for u in usuarios if u["status"] == estado]
        return sorted(usuarios, key=lambda u: u["createdAt"], reverse=True)

    @staticmethod
    def cambiar_estado(db: Session, user_id: str, estado: str, actor: UsuarioSesion) -> dict:
        if estado not in ESTADOS:
            raise HTTPException(400, 'Estado inválido. Usa "active" o "inactive".')
        if user_id == str(actor.id) and estado == "inactive":
            raise HTTPException(400, "No puedes deshabilitar tu propia cuenta activa.")
        objetivo = _buscar(db, user_id)
        if objetivo["role"] == "admin":
            raise HTTPException(400, "Las cuentas de Administrador se activan o desactivan en el sistema de "
                                     "Gestión de Usuarios, porque afecta su acceso a todos los sistemas.")
        gu.actualizar_usuario(int(user_id), activo=estado == "active")
        return _buscar(db, user_id)

    @staticmethod
    def cambiar_rol(db: Session, user_id: str, rol: str, actor: UsuarioSesion) -> dict:
        if rol not in ROLES:
            raise HTTPException(400, 'Rol inválido. Usa "candidate" o "admin".')
        rol = "admin" if rol == "company" else rol
        if user_id == str(actor.id) and rol == "candidate":
            raise HTTPException(400, "No puedes quitar permisos administrativos a tu propia cuenta desde este panel.")
        objetivo = _buscar(db, user_id)
        if objetivo["role"] != rol:
            ids = gu.ids_reclutamiento()
            gu.asignar_rol(int(user_id), ids.rol_administrador if rol == "admin" else ids.rol_candidato)
        return _buscar(db, user_id)


__all__ = ["UsuarioService"]
