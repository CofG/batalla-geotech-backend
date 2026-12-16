from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from Gestion_Usuarios.app.api.deps import requiere_permiso
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.models.modulo import Modulo
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.schemas.rbac import ModuloActualizar, ModuloCrear, ModuloRespuesta
from Gestion_Usuarios.app.services.crud_service import CrudService
router=APIRouter(prefix="/api/modulos",tags=["Módulos"])
@router.get("",response_model=list[ModuloRespuesta])
def listar(db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("MODULOS", "VER"))):return CrudService.listar(db,Modulo)
@router.post("",response_model=ModuloRespuesta,status_code=201)
def crear(datos:ModuloCrear,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("MODULOS", "CREAR"))):return CrudService.crear(db,Modulo,datos,"Módulo")
@router.put("/{modulo_id}",response_model=ModuloRespuesta)
def actualizar(modulo_id:int,datos:ModuloActualizar,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("MODULOS", "EDITAR"))):return CrudService.actualizar(db,Modulo,modulo_id,datos,"Módulo")
@router.delete("/{modulo_id}")
def eliminar(modulo_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("MODULOS", "ELIMINAR"))):return CrudService.desactivar(db,Modulo,modulo_id,"Módulo")
