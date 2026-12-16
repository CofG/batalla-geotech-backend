"""Reglas de postulaciones. Mismos mensajes y comportamiento que el backend Node anterior."""
import math
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.models.postulacion import DocumentoPostulacion, Postulacion, RespuestaMedicion
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.models.vacante import VacanteDocumento
from Reclutamiento.app.repositories.postulacion_repository import PostulacionRepository
from Reclutamiento.app.repositories.usuario_repository import UsuarioRepository
from Reclutamiento.app.repositories.vacante_repository import VacanteRepository
from Reclutamiento.app.schemas.postulacion import (
    EtapaEntrada, PerfilParcial, PostulacionEntrada, RevisionEntrada, SubsanarEntrada,
)
from Reclutamiento.app.services import almacenamiento
from Reclutamiento.app.services.autenticacion_service import perfil_a_dict, validar_mayor_de_edad
from Reclutamiento.app.services.vacante_service import es_staff

ESTADOS = ("Postulado", "En Revisión", "Preseleccionado", "Entrevistado", "Contratado", "Descartado")
ESTADOS_DOCUMENTO = ("Pendiente de revisión", "Aprobado", "Rechazado")
# Campo del frontend → columna de candidate_profiles
COLUMNAS_PERFIL = {
    "firstName": "first_name", "lastName": "last_name", "phone": "phone", "gender": "gender",
    "birthDate": "birth_date", "cityResidence": "city_residence",
    "disabilityDeclaration": "disability_declaration", "disabilityDetails": "disability_details",
}


# ---------- Reglas de etapas (iguales a recruitmentRules.ts) ----------
def etapa_para_estado(estado: str, total: int, actual: int) -> int:
    maximo = max(0, total - 1)
    return {"Postulado": 0, "En Revisión": min(1, maximo), "Preseleccionado": min(2, maximo),
            "Entrevistado": min(3, maximo), "Contratado": maximo}.get(estado, actual)  # Descartado: se queda donde está


def estado_para_etapa(indice: int, total: int) -> str:
    if indice <= 0:
        return "Postulado"
    if total >= 2 and indice >= total - 1:
        return "Contratado"
    return {1: "En Revisión", 2: "Preseleccionado"}.get(indice, "Entrevistado")


def calcular_match(requisitos, respuestas) -> int:
    """% de coincidencia: cada habilidad pesa 2 si es obligatoria, 1 si no."""
    if not requisitos:
        return 100
    puntajes = {r.requirementId: r.score for r in respuestas}
    total = ganado = 0
    for req in requisitos:
        peso = 2 if req.is_mandatory else 1
        total += peso
        puntaje = max(0, min(5, puntajes.get(req.id, 0)))
        esperado = max(1, min(5, req.min_score_expected or 1))
        ganado += min(1, puntaje / esperado) * peso
    return redondear(ganado / max(1, total) * 100)


def redondear(valor: float) -> int:
    """Redondeo como Math.round de JavaScript (round() de Python lleva 66.5 a 66)."""
    return int(math.floor(valor + 0.5))


def perfil_completo(p: dict) -> bool:
    campos = ("firstName", "lastName", "email", "phone", "gender", "birthDate", "cityResidence", "disabilityDeclaration")
    if not all((p.get(c) or "").strip() for c in campos):
        return False
    return p["disabilityDeclaration"] != "Con discapacidad declarada" or bool((p.get("disabilityDetails") or "").strip())


# ---------- Conversión al formato JobApplication del frontend ----------
def url_documento(d: DocumentoPostulacion) -> str:
    """Nunca se expone dónde está guardado el archivo: se sirve por una ruta protegida."""
    if almacenamiento.es_archivo_guardado(d.file_url):
        return f"/api/applications/{quote(d.application_id, safe='')}/documents/{quote(d.document_id, safe='')}/file"
    return d.file_url


def envio_a_dict(e, h: dict) -> dict:
    """Examen rendido en formato ExamSubmission. h = hijos cargados con PostulacionRepository.get_hijos."""
    respuestas = []
    for r in h["respuestas"].get(e.id, []):
        d = {"questionId": r.question_id, "pointsAwarded": r.points_awarded}
        indices = sorted(s.option_index for s in h["seleccionadas"].get(r.id, []))
        if indices:
            d["selectedOptionIndexes"] = indices
        if r.text_answer is not None:
            d["textAnswer"] = r.text_answer
        respuestas.append(d)
    return {"id": e.id, "examId": e.exam_id, "examTitle": e.exam_title, "answers": respuestas,
            "totalScore": e.total_score, "maxScore": e.max_score, "needsManualReview": e.needs_manual_review,
            "warningsCount": e.warnings_count, "autoSubmittedByWarnings": e.auto_submitted_by_warnings}


def armar_postulaciones(db: Session, filas: list[Postulacion]) -> list[dict]:
    if not filas:
        return []
    h = PostulacionRepository.get_hijos(db, [p.id for p in filas])
    envio = lambda e: envio_a_dict(e, h)  # noqa: E731

    resultado = []
    for p in filas:
        documentos = [{k: v for k, v in {
            "id": d.id, "documentId": d.document_id, "documentName": d.document_name, "fileName": d.file_name,
            "fileSize": d.file_size, "fileUrl": url_documento(d),
            "storageProvider": "google_drive" if d.storage_provider == "google_drive" else "local",
            "status": d.status or "Pendiente de revisión", "comentarioRechazo": d.comentario_rechazo,
            "resubmittedAt": d.resubmitted_at.isoformat() if d.resubmitted_at else None,
        }.items() if v is not None} for d in h["documentos"].get(p.id, [])]
        copia = dict(p.candidate_profile_snapshot or {})
        resultado.append({
            "id": p.id, "vacancyId": p.vacancy_id, "candidateId": str(p.candidate_id),
            "candidateProfile": {**copia, "uploadedDocuments": documentos or copia.get("uploadedDocuments", [])},
            "submittedAt": p.submitted_at.isoformat(), "currentStageIndex": p.current_stage_index,
            "status": p.status or "Postulado", "matchScorePercentage": p.match_score_percentage, "notes": p.notes,
            "answers": [{"requirementId": m.requirement_id, "skillName": m.skill_name, "score": m.score}
                        for m in h["mediciones"].get(p.id, [])],
            "examSubmissions": [envio(e) for e in h["envios"].get(p.id, [])],
        })
    return resultado


class PostulacionService:
    @staticmethod
    def listar(db: Session, usuario: UsuarioSesion, vacancy_id: str | None) -> list[dict]:
        # El staff ve todas; el postulante solo las suyas.
        candidato = None if es_staff(usuario) else usuario.id
        return armar_postulaciones(db, PostulacionRepository.get_all(db, candidato, vacancy_id))

    @staticmethod
    def crear(db: Session, usuario: UsuarioSesion, datos: PostulacionEntrada) -> dict:
        if not datos.vacancyId:
            raise HTTPException(400, "Debes seleccionar una convocatoria.")
        vacante = VacanteRepository.get_by_id(db, datos.vacancyId)
        if not vacante:
            raise HTTPException(404, "La convocatoria no existe.")
        if vacante.status != "activa":
            raise HTTPException(400, "Esta convocatoria ya no acepta nuevas postulaciones.")
        if PostulacionRepository.existe(db, vacante.id, usuario.id):
            raise HTTPException(409, "Ya enviaste una postulación para esta convocatoria.")

        perfil = UsuarioRepository.get_perfil(db, usuario.id)
        base = perfil_a_dict(perfil) if perfil else None
        if not base or not perfil_completo(base):
            raise HTTPException(400, "Debes completar tu perfil de postulante antes de enviar una postulación.")

        # El asistente puede corregir datos del perfil al postular: se combinan con lo guardado.
        cambios = datos.candidateProfile or PerfilParcial()
        combinado = dict(base)
        for campo in ("firstName", "lastName", "phone", "birthDate", "cityResidence"):
            combinado[campo] = (getattr(cambios, campo) or "").strip() or base[campo]
        combinado["gender"] = cambios.gender or base["gender"]
        combinado["disabilityDeclaration"] = cambios.disabilityDeclaration or base["disabilityDeclaration"]
        if cambios.disabilityDeclaration == "Con discapacidad declarada":
            combinado["disabilityDetails"] = (cambios.disabilityDetails or "").strip() or base["disabilityDetails"]
        elif cambios.disabilityDeclaration:
            combinado["disabilityDetails"] = None
        combinado["isComplete"] = True
        error_edad = validar_mayor_de_edad(combinado["birthDate"])
        if error_edad:
            raise HTTPException(400, error_edad)

        postulacion_id = str(uuid.uuid4())
        documentos_entrada = datos.uploadedDocuments if datos.uploadedDocuments is not None else (cambios.uploadedDocuments or [])
        sin_data_url = lambda url: None if (url or "").startswith("data:") else url  # noqa: E731
        copia = {**combinado, "cvFileName": cambios.cvFileName, "cvFileSize": cambios.cvFileSize,
                 "cvFileUrl": sin_data_url(cambios.cvFileUrl), "academicRecordFileName": cambios.academicRecordFileName,
                 "academicRecordSize": cambios.academicRecordSize, "academicRecordUrl": sin_data_url(cambios.academicRecordUrl)}
        copia = {k: v for k, v in copia.items() if v is not None}

        # Archivos a disco primero; si algo falla después, se borran.
        try:
            hijos = [RespuestaMedicion(id=str(uuid.uuid4()), application_id=postulacion_id, requirement_id=r.requirementId,
                                       skill_name=r.skillName, score=int(max(0, min(5, r.score))))
                     for r in datos.answers]
            for d in documentos_entrada:
                hijos.append(DocumentoPostulacion(
                    id=str(uuid.uuid4()), application_id=postulacion_id, document_id=d.documentId,
                    document_name=d.documentName, file_name=d.fileName, file_size=d.fileSize or "PDF",
                    file_url=almacenamiento.guardar(d.fileUrl, postulacion_id, d.fileName)
                    if d.fileUrl.startswith("data:") else "#",
                    storage_provider="local", status="Pendiente de revisión",
                ))

            # El perfil guardado también se actualiza con lo corregido en el asistente.
            for campo, columna in COLUMNAS_PERFIL.items():
                setattr(perfil, columna, combinado.get(campo))
            perfil.is_complete, perfil.updated_at = True, datetime.now(timezone.utc)

            postulacion = Postulacion(
                id=postulacion_id, vacancy_id=vacante.id, candidate_id=usuario.id, candidate_profile_snapshot=copia,
                current_stage_index=0, status="Postulado",
                match_score_percentage=calcular_match(PostulacionRepository.requisitos_medicion(db, vacante.id), datos.answers),
            )
            PostulacionRepository.crear(db, perfil, postulacion, hijos)
        except Exception:
            almacenamiento.borrar_carpeta(postulacion_id)
            raise
        return armar_postulaciones(db, [postulacion])[0]

    @staticmethod
    def actualizar_etapa(db: Session, postulacion_id: str, datos: EtapaEntrada) -> dict:
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        total = max(2, PostulacionRepository.contar_etapas(db, postulacion.vacancy_id))
        enviados = datos.model_fields_set
        estado, indice = postulacion.status or "Postulado", postulacion.current_stage_index

        if "status" in enviados:
            if datos.status not in ESTADOS:
                raise HTTPException(400, "Estado de postulación inválido.")
            estado = datos.status
            indice = (max(0, min(total - 1, datos.currentStageIndex)) if datos.currentStageIndex is not None
                      else etapa_para_estado(estado, total, indice))
        elif datos.currentStageIndex is not None:
            indice = max(0, min(total - 1, datos.currentStageIndex))
            if estado != "Descartado":
                estado = estado_para_etapa(indice, total)

        postulacion.status, postulacion.current_stage_index = estado, indice
        if "notes" in enviados:
            postulacion.notes = datos.notes
        postulacion.updated_at = datetime.now(timezone.utc)
        PostulacionRepository.guardar(db, postulacion)
        return armar_postulaciones(db, [postulacion])[0]

    @staticmethod
    def eliminar(db: Session, postulacion_id: str, usuario: UsuarioSesion) -> None:
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        if not es_staff(usuario):
            if postulacion.candidate_id != usuario.id:
                raise HTTPException(403, "No tienes permiso para eliminar esta postulación.")
            if postulacion.status != "Postulado":
                raise HTTPException(400, "Solo puedes retirar tu postulación mientras se encuentre en estado Postulado.")
        PostulacionRepository.delete(db, postulacion)
        almacenamiento.borrar_carpeta(postulacion_id)

    # ---------- Documentos ----------
    @staticmethod
    def revisar_documento(db: Session, postulacion_id: str, documento_id: str, revisor: UsuarioSesion, datos: RevisionEntrada) -> dict:
        if datos.status not in ESTADOS_DOCUMENTO:
            raise HTTPException(400, "Estado de revisión documental inválido.")
        comentario = (datos.comentarioRechazo or "").strip()
        if datos.status == "Rechazado" and not comentario:
            raise HTTPException(400, "Debes ingresar un comentario obligatorio explicando el motivo del rechazo.")
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        documento = PostulacionRepository.get_documento(db, postulacion_id, documento_id)
        if not documento:
            raise HTTPException(404, "El documento no fue encontrado en este expediente.")
        documento.status = datos.status
        documento.comentario_rechazo = comentario if datos.status == "Rechazado" else None
        documento.reviewed_by_user_id = revisor.id
        documento.updated_at = datetime.now(timezone.utc)
        PostulacionRepository.guardar(db, documento)
        return armar_postulaciones(db, [postulacion])[0]

    @staticmethod
    def subsanar_documento(db: Session, postulacion_id: str, documento_id: str, usuario: UsuarioSesion, datos: SubsanarEntrada) -> dict:
        """El postulante vuelve a subir un documento (normalmente uno rechazado)."""
        if not datos.fileName.strip() or not datos.fileUrl.strip():
            raise HTTPException(400, "Debes adjuntar el nuevo archivo para subsanar el documento.")
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        if postulacion.candidate_id != usuario.id and not es_staff(usuario):
            raise HTTPException(403, "No tienes permiso para modificar este documento.")
        if postulacion.status == "Descartado":
            raise HTTPException(403, "Tu postulación ha sido descartada. Ya no puedes subir ni subsanar documentos.")
        if not datos.fileUrl.startswith("data:"):
            raise HTTPException(400, "Debes adjuntar el nuevo archivo para subsanar el documento.")

        documento = PostulacionRepository.get_documento(db, postulacion_id, documento_id)
        anterior = documento.file_url if documento else None
        if not documento:
            requerido = db.get(VacanteDocumento, documento_id)
            documento = DocumentoPostulacion(
                id=str(uuid.uuid4()), application_id=postulacion_id, document_id=documento_id,
                document_name=requerido.name if requerido and requerido.vacancy_id == postulacion.vacancy_id else documento_id,
            )
        nueva_ruta = almacenamiento.guardar(datos.fileUrl, postulacion_id, datos.fileName)
        ahora = datetime.now(timezone.utc)
        documento.file_name, documento.file_size, documento.file_url = datos.fileName.strip(), datos.fileSize or "PDF", nueva_ruta
        documento.storage_provider, documento.status, documento.comentario_rechazo = "local", "Pendiente de revisión", None
        documento.resubmitted_at, documento.updated_at = ahora, ahora
        try:
            PostulacionRepository.guardar(db, documento)
        except Exception:
            almacenamiento.borrar(nueva_ruta)
            raise
        almacenamiento.borrar(anterior)  # el archivo reemplazado ya no se necesita
        return armar_postulaciones(db, [postulacion])[0]

    @staticmethod
    def obtener_archivo(db: Session, postulacion_id: str, documento_id: str, usuario: UsuarioSesion) -> tuple[bytes, str, str]:
        """Devuelve (contenido, tipo MIME, nombre). Solo el dueño de la postulación o el staff."""
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        if postulacion.candidate_id != usuario.id and not es_staff(usuario):
            raise HTTPException(403, "No tienes permiso para acceder a este documento.")
        documento = PostulacionRepository.get_documento(db, postulacion_id, documento_id)
        archivo = almacenamiento.leer(documento.file_url) if documento and documento.file_url else None
        if not archivo:
            raise HTTPException(404, "El archivo solicitado no está disponible.")
        contenido, mime = archivo
        return contenido, mime, documento.file_name


__all__ = ["PostulacionService"]
