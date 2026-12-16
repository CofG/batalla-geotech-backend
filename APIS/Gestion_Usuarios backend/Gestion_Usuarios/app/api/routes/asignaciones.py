from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from Gestion_Usuarios.app.api.deps import requiere_permiso
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.models import Modulo, Permiso, Rol, RolPermiso, Sistema, Usuario, UsuarioRolSistema
from Gestion_Usuarios.app.schemas.asignacion import RolPermisoRespuesta, UsuarioRolSistemaCrear, UsuarioRolSistemaRespuesta

router = APIRouter(prefix="/api", tags=["Asignaciones"])


@router.get("/asignaciones/usuarios", response_model=list[UsuarioRolSistemaRespuesta])
def listar_roles_usuario(usuario_id: int | None = None, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("USUARIOS", "VER"))):
    consulta = db.query(UsuarioRolSistema)
    if usuario_id:
        consulta = consulta.filter(UsuarioRolSistema.usuario_id == usuario_id)
    return consulta.all()


@router.post("/asignaciones/usuarios", response_model=UsuarioRolSistemaRespuesta, status_code=status.HTTP_201_CREATED)
def asignar_rol_usuario(datos: UsuarioRolSistemaCrear, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("USUARIOS", "EDITAR"))):
    usuario, sistema, rol = db.get(Usuario, datos.usuario_id), db.get(Sistema, datos.sistema_id), db.get(Rol, datos.rol_id)
    if not usuario or not sistema or not rol:
        raise HTTPException(404, "Usuario, sistema o rol no encontrado")
    if rol.sistema_id != sistema.sistema_id:
        raise HTTPException(400, "El rol no pertenece al sistema indicado")
    existente = db.query(UsuarioRolSistema).filter(UsuarioRolSistema.usuario_id == datos.usuario_id, UsuarioRolSistema.sistema_id == datos.sistema_id).first()
    if existente:
        existente.rol_id = datos.rol_id
        db.commit(); db.refresh(existente)
        return existente
    asignacion = UsuarioRolSistema(**datos.model_dump())
    db.add(asignacion); db.commit(); db.refresh(asignacion)
    return asignacion


@router.delete("/asignaciones/usuarios/{usuario_id}/sistemas/{sistema_id}")
def retirar_rol_usuario(usuario_id: int, sistema_id: int, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("USUARIOS", "EDITAR"))):
    asignacion = db.query(UsuarioRolSistema).filter(UsuarioRolSistema.usuario_id == usuario_id, UsuarioRolSistema.sistema_id == sistema_id).first()
    if not asignacion:
        raise HTTPException(404, "Asignación no encontrada")
    db.delete(asignacion); db.commit()
    return {"detalle": "Rol retirado del usuario"}


@router.get("/roles/{rol_id}/permisos", response_model=list[RolPermisoRespuesta])
def listar_permisos_rol(rol_id: int, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("ROLES", "VER"))):
    return db.query(RolPermiso).filter(RolPermiso.rol_id == rol_id).all()


@router.post("/roles/{rol_id}/permisos/{permiso_id}", response_model=RolPermisoRespuesta, status_code=status.HTTP_201_CREATED)
def asignar_permiso_rol(rol_id: int, permiso_id: int, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("ROLES", "EDITAR"))):
    rol, permiso = db.get(Rol, rol_id), db.get(Permiso, permiso_id)
    if not rol or not permiso:
        raise HTTPException(404, "Rol o permiso no encontrado")
    modulo = db.get(Modulo, permiso.modulo_id)
    if not modulo or modulo.sistema_id != rol.sistema_id:
        raise HTTPException(400, "El permiso debe pertenecer al mismo sistema que el rol")
    existente = db.query(RolPermiso).filter(RolPermiso.rol_id == rol_id, RolPermiso.permiso_id == permiso_id).first()
    if existente:
        return existente
    asignacion = RolPermiso(rol_id=rol_id, permiso_id=permiso_id)
    db.add(asignacion); db.commit(); db.refresh(asignacion)
    return asignacion


@router.delete("/roles/{rol_id}/permisos/{permiso_id}")
def retirar_permiso_rol(rol_id: int, permiso_id: int, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("ROLES", "EDITAR"))):
    asignacion = db.query(RolPermiso).filter(RolPermiso.rol_id == rol_id, RolPermiso.permiso_id == permiso_id).first()
    if not asignacion:
        raise HTTPException(404, "Asignación no encontrada")
    db.delete(asignacion); db.commit()
    return {"detalle": "Permiso retirado del rol"}
