from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from Gestion_Usuarios.app.api.deps import requiere_permiso, usuario_actual
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.core.security import hash_password
from Gestion_Usuarios.app.models import Rol, Sistema, UsuarioRolSistema
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.schemas.usuario import UsuarioActualizar, UsuarioCrear, UsuarioRespuesta
from Gestion_Usuarios.app.schemas.usuario_sistema import UsuariosPorSistemaRespuesta

router=APIRouter(prefix="/api/usuarios",tags=["Usuarios"])


@router.get("/por-sistema/{codigo_sistema}", response_model=UsuariosPorSistemaRespuesta)
def listar_por_sistema(
    codigo_sistema: str,
    db: Session = Depends(get_db),
    solicitante: Usuario = Depends(usuario_actual),
):
    """Lista usuarios activos asignados al sistema indicado.

    El solicitante también debe tener acceso al sistema pedido; así un usuario de
    ERP no puede consultar los asesores de CRM solo con conocer el código.
    """
    codigo = codigo_sistema.strip().upper()
    sistema = (
        db.query(Sistema)
        .filter(func.upper(Sistema.codigo) == codigo, Sistema.activo == True)  # noqa: E712
        .first()
    )
    if not sistema:
        raise HTTPException(404, "Sistema no encontrado o inactivo")

    tiene_acceso = (
        db.query(UsuarioRolSistema.usuario_rol_sistema_id)
        .join(Rol, UsuarioRolSistema.rol_id == Rol.rol_id)
        .filter(
            UsuarioRolSistema.usuario_id == solicitante.usuario_id,
            UsuarioRolSistema.sistema_id == sistema.sistema_id,
            Rol.sistema_id == sistema.sistema_id,
            Rol.activo == True,  # noqa: E712
        )
        .first()
    )
    if not tiene_acceso:
        raise HTTPException(403, "No tiene acceso a este sistema")

    filas = (
        db.query(Usuario, Rol)
        .join(UsuarioRolSistema, UsuarioRolSistema.usuario_id == Usuario.usuario_id)
        .join(Rol, UsuarioRolSistema.rol_id == Rol.rol_id)
        .filter(
            UsuarioRolSistema.sistema_id == sistema.sistema_id,
            Rol.sistema_id == sistema.sistema_id,
            Usuario.activo == True,  # noqa: E712
            Rol.activo == True,  # noqa: E712
        )
        .order_by(Usuario.nombre, Usuario.username)
        .all()
    )
    return {
        "codigo_sistema": sistema.codigo,
        "usuarios": [
            {
                "usuario_id": usuario.usuario_id,
                "username": usuario.username,
                "nombre": usuario.nombre,
                "email": usuario.email,
                "rol": {"rol_id": rol.rol_id, "nombre": rol.nombre},
            }
            for usuario, rol in filas
        ],
    }

@router.get("",response_model=list[UsuarioRespuesta])
def listar(db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("USUARIOS", "VER"))): return db.query(Usuario).all()
@router.get("/{usuario_id}",response_model=UsuarioRespuesta)
def obtener(usuario_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("USUARIOS", "VER"))):
    obj=db.get(Usuario,usuario_id)
    if not obj:raise HTTPException(404,"Usuario no encontrado")
    return obj
@router.post("",response_model=UsuarioRespuesta,status_code=201)
def crear(datos:UsuarioCrear,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("USUARIOS", "CREAR"))):
    obj=Usuario(username=datos.username,nombre=datos.nombre,email=datos.email,password_hash=hash_password(datos.password),activo=datos.activo);db.add(obj);db.commit();db.refresh(obj);return obj
@router.put("/{usuario_id}",response_model=UsuarioRespuesta)
def actualizar(usuario_id:int,datos:UsuarioActualizar,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("USUARIOS", "EDITAR"))):
    obj=db.get(Usuario,usuario_id)
    if not obj:raise HTTPException(404,"Usuario no encontrado")
    for k,v in datos.model_dump(exclude_unset=True).items(): setattr(obj,"password_hash" if k=="password" else k,hash_password(v) if k=="password" else v)
    db.commit();db.refresh(obj);return obj
@router.delete("/{usuario_id}")
def eliminar(usuario_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("USUARIOS", "ELIMINAR"))):
    obj=db.get(Usuario,usuario_id)
    if not obj:raise HTTPException(404,"Usuario no encontrado")
    obj.activo=False;db.commit();return {"detalle":"Usuario desactivado"}
