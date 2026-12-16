"""Rutas /api/applications (postulaciones y sus documentos). Mismas URLs y respuestas que espera el frontend."""
import re
import unicodedata
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from Reclutamiento.app.api.deps import requiere_staff, usuario_actual
from Reclutamiento.app.core.database import get_db
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.schemas.postulacion import (
    EtapaEntrada, PostulacionEntrada, PostulacionEnvoltura, PostulacionesEnvoltura, RevisionEntrada, SubsanarEntrada,
)
from Reclutamiento.app.schemas.vacante import OkRespuesta
from Reclutamiento.app.services.postulacion_service import PostulacionService

router = APIRouter(prefix="/api/applications", tags=["Postulaciones"])
OPCIONES = {"response_model_exclude_none": True}


@router.get("", response_model=PostulacionesEnvoltura, **OPCIONES)
def listar(vacancyId: str | None = None, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    """Staff: todas (o las de una vacante). Postulante: solo las suyas."""
    return {"applications": PostulacionService.listar(db, usuario, vacancyId)}


@router.post("", response_model=PostulacionEnvoltura, status_code=201, **OPCIONES)
def postular(datos: PostulacionEntrada, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    return {"application": PostulacionService.crear(db, usuario, datos)}


@router.patch("/{postulacion_id}/stage-status", response_model=PostulacionEnvoltura, **OPCIONES)
def cambiar_etapa(postulacion_id: str, datos: EtapaEntrada, db: Session = Depends(get_db), _: UsuarioSesion = Depends(requiere_staff)):
    return {"application": PostulacionService.actualizar_etapa(db, postulacion_id, datos)}


@router.delete("/{postulacion_id}", response_model=OkRespuesta)
def eliminar(postulacion_id: str, db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    """El postulante puede retirarse solo mientras esté en 'Postulado'. El staff, siempre."""
    PostulacionService.eliminar(db, postulacion_id, usuario)
    return {"ok": True}


# ---------- Documentos del expediente ----------
@router.patch("/{postulacion_id}/documents/{documento_id}/review", response_model=PostulacionEnvoltura, **OPCIONES)
def revisar_documento(postulacion_id: str, documento_id: str, datos: RevisionEntrada,
                      db: Session = Depends(get_db), revisor: UsuarioSesion = Depends(requiere_staff)):
    """RR. HH. aprueba o rechaza (con comentario obligatorio) un documento."""
    return {"application": PostulacionService.revisar_documento(db, postulacion_id, documento_id, revisor, datos)}


@router.post("/{postulacion_id}/documents/{documento_id}/resubmit", response_model=PostulacionEnvoltura, **OPCIONES)
def subsanar_documento(postulacion_id: str, documento_id: str, datos: SubsanarEntrada,
                       db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    """El postulante reemplaza un documento; vuelve a quedar 'Pendiente de revisión'."""
    return {"application": PostulacionService.subsanar_documento(db, postulacion_id, documento_id, usuario, datos)}


def content_disposition(nombre: str, inline: bool) -> str:
    """Nombre seguro para la cabecera (RFC 5987), igual que el backend Node."""
    crudo = re.sub(r"[\r\n]", "", nombre or "documento")[:180]
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", crudo) if not unicodedata.combining(c))
    ascii_ = re.sub(r'[^\x20-\x7E]|["\\;]', "_", sin_tildes).strip() or "documento"
    return f"{'inline' if inline else 'attachment'}; filename=\"{ascii_}\"; filename*=UTF-8''{quote(crudo, safe='')}"


@router.get("/{postulacion_id}/documents/{documento_id}/file", response_class=Response,
            responses={200: {"content": {"application/pdf": {}, "image/*": {}}}})
def ver_archivo(postulacion_id: str, documento_id: str, download: str | None = None,
                db: Session = Depends(get_db), usuario: UsuarioSesion = Depends(usuario_actual)):
    """PDF e imágenes se muestran en el navegador; con ?download=1 (o Word) se descargan."""
    contenido, mime, nombre = PostulacionService.obtener_archivo(db, postulacion_id, documento_id, usuario)
    inline = download != "1" and (mime == "application/pdf" or mime.startswith("image/"))
    return Response(contenido, media_type=mime, headers={
        "X-Content-Type-Options": "nosniff", "Content-Disposition": content_disposition(nombre, inline),
    })
