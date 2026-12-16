"""Guarda los documentos de los postulantes en disco (no en la BD).

El frontend envía cada archivo como "data URL" (base64). Aquí se valida, se decodifica
y se escribe en ARCHIVOS_DIR/<postulación>/. En la BD solo queda "archivo:<ruta>".
"""
import base64
import binascii
import re
import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException

from Reclutamiento.app.core.config import ARCHIVOS_DIR

PREFIJO = "archivo:"
MAX_BYTES = 6 * 1024 * 1024  # mismo límite que el frontend
# Mismos tipos que acepta el formulario: .pdf, .doc, .docx, .png, .jpg, .jpeg
EXTENSIONES = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
}
DATA_URL_RE = re.compile(r"^data:([^;,]+);base64,(.*)$", re.DOTALL)


def es_archivo_guardado(file_url: str | None) -> bool:
    return bool(file_url) and (file_url.startswith(PREFIJO) or file_url.startswith("data:"))


def guardar(data_url: str, carpeta: str, nombre_original: str) -> str:
    """Valida y escribe el archivo. Devuelve la referencia que se guarda en la BD."""
    coincide = DATA_URL_RE.match(data_url or "")
    if not coincide:
        raise HTTPException(400, f'El archivo "{nombre_original}" no tiene un formato válido.')
    mime = coincide.group(1).strip().lower()
    if mime not in EXTENSIONES:
        raise HTTPException(400, f'El archivo "{nombre_original}" no es un tipo permitido (PDF, Word o imagen PNG/JPG).')
    try:
        contenido = base64.b64decode(coincide.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, f'El archivo "{nombre_original}" está dañado.')
    if len(contenido) > MAX_BYTES:
        raise HTTPException(400, f'El archivo "{nombre_original}" supera el límite máximo permitido de 6 MB.')

    # Nombre aleatorio: nunca se usa el nombre que manda el usuario como ruta.
    relativa = Path(carpeta) / f"{uuid.uuid4()}{EXTENSIONES[mime]}"
    destino = ARCHIVOS_DIR / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return PREFIJO + relativa.as_posix()


def leer(file_url: str) -> tuple[bytes, str] | None:
    """Devuelve (contenido, tipo MIME) o None si no hay archivo. Soporta el formato antiguo data: en BD."""
    if file_url.startswith("data:"):
        coincide = DATA_URL_RE.match(file_url)
        if not coincide:
            return None
        mime = coincide.group(1).strip().lower()
        return base64.b64decode(coincide.group(2)), mime
    if file_url.startswith(PREFIJO):
        ruta = (ARCHIVOS_DIR / file_url[len(PREFIJO):]).resolve()
        if ARCHIVOS_DIR.resolve() not in ruta.parents or not ruta.is_file():
            return None
        extension = ruta.suffix.lower()
        mime = next((m for m, e in EXTENSIONES.items() if e == extension), "application/octet-stream")
        return ruta.read_bytes(), mime
    return None


def borrar(file_url: str | None) -> None:
    if file_url and file_url.startswith(PREFIJO):
        (ARCHIVOS_DIR / file_url[len(PREFIJO):]).unlink(missing_ok=True)


def borrar_carpeta(carpeta: str) -> None:
    ruta = (ARCHIVOS_DIR / carpeta).resolve()
    if ARCHIVOS_DIR.resolve() in ruta.parents:
        shutil.rmtree(ruta, ignore_errors=True)
