from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from Gestion_Usuarios.app.api.deps import requiere_permiso
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.models.rol import Rol
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.schemas.rbac import RolActualizar, RolCrear, RolRespuesta
from Gestion_Usuarios.app.services.crud_service import CrudService
router=APIRouter(prefix="/api/roles",tags=["Roles"])
@router.get("",response_model=list[RolRespuesta])
def listar(db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("ROLES", "VER"))):return CrudService.listar(db,Rol)
@router.post("",response_model=RolRespuesta,status_code=201)
def crear(datos:RolCrear,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("ROLES", "CREAR"))):return CrudService.crear(db,Rol,datos,"Rol")
@router.put("/{rol_id}",response_model=RolRespuesta)
def actualizar(rol_id:int,datos:RolActualizar,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("ROLES", "EDITAR"))):return CrudService.actualizar(db,Rol,rol_id,datos,"Rol")
@router.delete("/{rol_id}")
def eliminar(rol_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("ROLES", "ELIMINAR"))):return CrudService.desactivar(db,Rol,rol_id,"Rol")
