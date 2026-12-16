from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from Gestion_Usuarios.app.api.deps import requiere_permiso
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.models.permiso import Permiso
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.schemas.rbac import PermisoActualizar, PermisoCrear, PermisoRespuesta
from Gestion_Usuarios.app.services.crud_service import CrudService
router=APIRouter(prefix="/api/permisos",tags=["Permisos"])
@router.get("",response_model=list[PermisoRespuesta])
def listar(db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("PERMISOS", "VER"))):return CrudService.listar(db,Permiso)
@router.post("",response_model=PermisoRespuesta,status_code=201)
def crear(datos:PermisoCrear,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("PERMISOS", "CREAR"))):return CrudService.crear(db,Permiso,datos,"Permiso")
@router.put("/{permiso_id}",response_model=PermisoRespuesta)
def actualizar(permiso_id:int,datos:PermisoActualizar,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("PERMISOS", "EDITAR"))):return CrudService.actualizar(db,Permiso,permiso_id,datos,"Permiso")
@router.delete("/{permiso_id}")
def eliminar(permiso_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("PERMISOS", "ELIMINAR"))):return CrudService.desactivar(db,Permiso,permiso_id,"Permiso")
