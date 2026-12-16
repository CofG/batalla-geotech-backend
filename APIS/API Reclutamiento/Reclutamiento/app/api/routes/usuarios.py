"""Rutas /api/users: panel de usuarios del administrador. Solo staff."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import requiere_staff
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.usuario import EstadoUsuarioEntrada, RolUsuarioEntrada, UsuarioEnvoltura, UsuariosEnvoltura
from Reclutamiento.app.services.usuario_service import UsuarioService

router = APIRouter(prefix="/api/users", tags=["Usuarios"])
OPCIONES = {"response_model_exclude_none": True}


@router.get("", response_model=UsuariosEnvoltura, **OPCIONES)
def listar(search: str | None = None, role: str | None = None, status: str | None = None,
           db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"users": UsuarioService.listar(db, search, role, status)}


@router.patch("/{user_id}/status", response_model=UsuarioEnvoltura, **OPCIONES)
def cambiar_estado(user_id: str, datos: EstadoUsuarioEntrada, db: Session = Depends(get_db), actor: UsuarioSesion = Depends(requiere_staff)):
    return {"user": UsuarioService.cambiar_estado(db, user_id.strip(), datos.status.strip(), actor)}


@router.patch("/{user_id}/role", response_model=UsuarioEnvoltura, **OPCIONES)
def cambiar_rol(user_id: str, datos: RolUsuarioEntrada, db: Session = Depends(get_db), actor: UsuarioSesion = Depends(requiere_staff)):
    return {"user": UsuarioService.cambiar_rol(db, user_id.strip(), datos.role.strip(), actor)}
