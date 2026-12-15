"""Validación de documentos del postulante (equivale a backend/utils/fileValidation.ts)."""
import base64
import binascii
import re
import unicodedata
from urllib.parse import quote

from Reclutamiento.app.core.errors import AppError

MAX_DOCUMENT_BYTES = 6 * 1024 * 1024

_MIME_BY_KIND = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_EXTENSIONS_BY_KIND = {"pdf": ["pdf"], "png": ["png"], "jpeg": ["jpg", "jpeg"], "doc": ["doc"], "docx": ["docx"]}
_DATA_URL_RE = re.compile(r"^data:([^;,]*);base64,([A-Za-z0-9+/=\s]+)$")

ALLOWED_INLINE_DOCUMENT_MIMES = {"application/pdf", "image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp"}


def _detect_kind(buf: bytes) -> str | None:
    """Tipo REAL del archivo por sus primeros bytes (no confía en el nombre)."""
    if buf[:4] == b"%PDF":
        return "pdf"
    if buf[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if buf[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if buf[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "doc"
    if buf[:4] == b"PK\x03\x04":
        return "docx"
    return None


def _b64decode(text: str) -> bytes:
    """Decodifica como Buffer.from(x, 'base64') de Node (tolera relleno faltante)."""
    text = text.rstrip("=")
    text += "=" * (-len(text) % 4)
    try:
        return base64.b64decode(text)
    except (binascii.Error, ValueError):
        return b""


def validate_document_file(file_name, file_url) -> tuple[str, str]:
    """Valida un documento: solo archivos embebidos (data:...;base64), tamaño y tipo real.
    '#' se permite como marcador de "documento de ejemplo". Devuelve (file_url, file_name)."""
    name = re.sub(r"[\r\n\\/]", "_", file_name if isinstance(file_name, str) else "").strip()[:180]
    url = (file_url if isinstance(file_url, str) else "").strip()
    if not name:
        raise AppError(400, "El documento debe tener un nombre de archivo.")
    if url == "#":
        return "#", name

    match = _DATA_URL_RE.match(url)
    if not match:
        raise AppError(400, f'El archivo "{name}" no es válido. Adjunta el documento directamente desde tu equipo.')
    b64 = re.sub(r"\s", "", match.group(2))
    if (len(b64) * 3) // 4 > MAX_DOCUMENT_BYTES + 3:
        raise AppError(400, f'El archivo "{name}" supera el límite máximo de 6 MB.')
    buf = _b64decode(b64)
    if not buf:
        raise AppError(400, f'El archivo "{name}" está vacío.')
    if len(buf) > MAX_DOCUMENT_BYTES:
        raise AppError(400, f'El archivo "{name}" supera el límite máximo de 6 MB.')
    kind = _detect_kind(buf)
    if not kind:
        raise AppError(400, f'El archivo "{name}" no tiene un formato permitido (PDF, Word, PNG o JPG).')
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else name.lower()
    if ext not in _EXTENSIONS_BY_KIND[kind]:
        raise AppError(400, f'La extensión del archivo "{name}" no coincide con su contenido real.')
    return f"data:{_MIME_BY_KIND[kind]};base64,{b64}", name


def decode_stored_file(file_url: str) -> tuple[str, bytes] | None:
    """Archivo guardado como data URL -> (mime seguro, bytes). None si el formato no es válido."""
    match = re.match(r"^data:([^;]+);base64,(.+)$", file_url, re.S)
    if not match:
        return None
    raw_mime = match.group(1).lower().strip()
    if raw_mime in ALLOWED_INLINE_DOCUMENT_MIMES:
        mime = "image/jpeg" if raw_mime == "image/jpg" else raw_mime
    else:
        mime = "application/octet-stream"
    return mime, _b64decode(re.sub(r"[^A-Za-z0-9+/=]", "", match.group(2)))


def content_disposition(file_name: str, inline: bool) -> str:
    """Content-Disposition seguro para nombres con tildes (RFC 5987), igual que Node."""
    raw = re.sub(r"[\r\n]", "", file_name or "documento")[:180]
    ascii_name = "".join(c for c in unicodedata.normalize("NFD", raw) if not unicodedata.combining(c))
    ascii_name = re.sub(r"[^\x20-\x7E]", "_", ascii_name)
    ascii_name = re.sub(r'["\\;]', "_", ascii_name).strip() or "documento"
    utf8_name = quote(raw, safe="-_.!~")
    return f"{'inline' if inline else 'attachment'}; filename=\"{ascii_name}\"; filename*=UTF-8''{utf8_name}"
