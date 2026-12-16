from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from Gestion_Usuarios.app.api.deps import requiere_permiso
from Gestion_Usuarios.app.core.database import get_db
from Gestion_Usuarios.app.models.sistema import Sistema
from Gestion_Usuarios.app.models.usuario import Usuario
from Gestion_Usuarios.app.schemas.rbac import SistemaActualizar, SistemaCrear, SistemaRespuesta
from Gestion_Usuarios.app.services.crud_service import CrudService
router = APIRouter(prefix="/api/sistemas", tags=["Sistemas"])
@router.get("", response_model=list[SistemaRespuesta])
def listar(db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("SISTEMAS", "VER"))): return CrudService.listar(db, Sistema)
@router.post("", response_model=SistemaRespuesta, status_code=201)
def crear(datos: SistemaCrear, db: Session = Depends(get_db), _: Usuario = Depends(requiere_permiso("SISTEMAS", "CREAR"))): return CrudService.crear(db, Sistema, datos, "Sistema")
@router.put("/{sistema_id}", response_model=SistemaRespuesta)
def actualizar(sistema_id:int, datos:SistemaActualizar,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("SISTEMAS", "EDITAR"))): return CrudService.actualizar(db,Sistema,sistema_id,datos,"Sistema")
@router.delete("/{sistema_id}")
def eliminar(sistema_id:int,db:Session=Depends(get_db),_:Usuario=Depends(requiere_permiso("SISTEMAS", "ELIMINAR"))): return CrudService.desactivar(db,Sistema,sistema_id,"Sistema")
