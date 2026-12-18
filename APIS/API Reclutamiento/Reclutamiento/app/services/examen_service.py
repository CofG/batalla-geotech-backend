# Exámenes: guardar, rendir y calificar.
import math
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from Reclutamiento.app.models.examen import Examen, Opcion, Pregunta
from Reclutamiento.app.models.postulacion import EnvioExamen, OpcionSeleccionada, RasgoEnvio, RespuestaExamen
from Reclutamiento.app.core.sesion import UsuarioSesion
from Reclutamiento.app.repositories.postulacion_repository import PostulacionRepository
from Reclutamiento.app.repositories.vacante_repository import VacanteRepository, agrupar
from Reclutamiento.app.schemas.postulacion import CalificacionEntrada, EnvioExamenEntrada
from Reclutamiento.app.services import psicometria
from Reclutamiento.app.services.postulacion_service import envio_a_dict, redondear
from Reclutamiento.app.services.vacante_service import MODOS_EXAMEN, armar_vacantes, es_staff


def calificar(examen: Examen, preguntas: list[Pregunta], opciones: dict, entrada: EnvioExamenEntrada) -> dict:
    """Califica según el tipo de prueba."""
    advertencias = max(0, min(10, entrada.warningsCount or 0))
    automatico = bool(entrada.autoSubmittedByWarnings or advertencias >= 3)
    por_pregunta = {r.questionId: r for r in entrada.answers}
    comun = {"manual": False, "advertencias": advertencias, "auto": automatico}

    categoria = psicometria.categoria_de(examen, preguntas)
    if categoria == "mini_ipip":
        return {**psicometria.calificar_mini_ipip(preguntas, por_pregunta), **comun}
    if categoria == "situational_judgment":
        return {**psicometria.calificar_juicio(preguntas, opciones, por_pregunta, automatico), **comun}

    # Prueba normal: opción correcta y preguntas abiertas
    total = maximo = 0
    manual = False
    calificadas = []
    for p in preguntas:
        maximo += p.points
        r = por_pregunta.get(p.id)
        ops = opciones.get(p.id, [])
        if p.type == "open_text":
            manual = True
            calificadas.append({"pregunta": p, "texto": ((r.textAnswer if r else "") or "").strip(), "elegidos": [], "puntos": 0})
            continue
        elegidos = sorted({i for i in ((r.selectedOptionIndexes if r else None) or []) if 0 <= i < len(ops)})
        correctas = {i for i, o in enumerate(ops) if o.is_correct}
        puntos = 0
        if p.type == "single_choice":
            puntos = p.points if len(elegidos) == 1 and elegidos[0] in correctas else 0
        elif p.type == "multiple_choice" and correctas:
            bien = len([i for i in elegidos if i in correctas])
            mal = len(elegidos) - bien  # las marcadas incorrectas restan
            puntos = redondear(max(0, (bien - mal) / len(correctas)) * p.points)
        total += puntos
        calificadas.append({"pregunta": p, "elegidos": elegidos, "puntos": puntos})
    return {**comun, "total": total, "maximo": maximo, "manual": manual, "calificadas": calificadas,
            "rasgos": [], "perfil": None}


def envio_completo(db: Session, envio: EnvioExamen) -> dict:
    h = PostulacionRepository.get_hijos(db, [envio.application_id])
    return envio_a_dict(envio, h)


class ExamenService:
    @staticmethod
    def listar(db: Session, vacancy_id: str, usuario: UsuarioSesion | None) -> list[dict]:
        vacante = VacanteRepository.get_by_id(db, vacancy_id)
        if not vacante:
            raise HTTPException(404, "La convocatoria no existe.")
        staff = es_staff(usuario)
        examenes = armar_vacantes(db, [vacante], staff)[0]["exams"]
        if staff:
            return examenes
        if vacante.exam_access_mode == "admin_enabled_only":
            # Solo exámenes habilitados por el admin
            if not usuario:
                return []
            propias = [p for p in PostulacionRepository.get_all(db, usuario.id, vacancy_id) if p.status != "Descartado"]
            return [e for e in examenes if e["isEnabled"]] if propias else []
        return examenes

    @staticmethod
    def guardar(db: Session, vacancy_id: str, examenes: list, modo: str | None) -> list[dict]:
        vacante = VacanteRepository.get_by_id(db, vacancy_id)
        if not vacante:
            raise HTTPException(404, "La convocatoria no existe.")
        if modo in MODOS_EXAMEN:
            vacante.exam_access_mode = modo
            vacante.updated_at = datetime.now(timezone.utc)
        VacanteRepository.en_transaccion(db, lambda: VacanteRepository.sincronizar_examenes(db, vacancy_id, examenes))
        return armar_vacantes(db, [vacante], True)[0]["exams"]

    @staticmethod
    def rendir(db: Session, postulacion_id: str, examen_id: str, usuario: UsuarioSesion, entrada: EnvioExamenEntrada) -> dict:
        postulacion = PostulacionRepository.get_by_id(db, postulacion_id)
        if not postulacion:
            raise HTTPException(404, "La postulación no existe.")
        if postulacion.candidate_id != usuario.id and not es_staff(usuario):
            raise HTTPException(403, "No tienes permiso para rendir evaluaciones en esta postulación.")
        if postulacion.status == "Descartado":
            raise HTTPException(403, "Tu postulación ha finalizado (Descartado). No puedes enviar evaluaciones.")
        examen = db.get(Examen, examen_id)
        if not examen or examen.vacancy_id != postulacion.vacancy_id:
            raise HTTPException(404, "La evaluación no pertenece a esta convocatoria.")
        vacante = VacanteRepository.get_by_id(db, postulacion.vacancy_id)
        if vacante.exam_access_mode == "admin_enabled_only" and not examen.is_enabled:
            raise HTTPException(403, "Esta evaluación aún no está habilitada por RR. HH.")
        if PostulacionRepository.existe_envio(db, postulacion_id, examen_id):
            raise HTTPException(409, "Ya enviaste tus respuestas para esta evaluación.")

        preguntas = db.query(Pregunta).filter(Pregunta.exam_id == examen_id).order_by(Pregunta.sort_order).all()
        opciones = agrupar(db.query(Opcion).filter(Opcion.question_id.in_([p.id for p in preguntas] or [""]))
                           .order_by(Opcion.sort_order).all(), "question_id")
        nota = calificar(examen, preguntas, opciones, entrada)

        envio = EnvioExamen(
            id=str(uuid.uuid4()), application_id=postulacion_id, exam_id=examen_id, exam_title=examen.title,
            total_score=nota["total"], max_score=nota["maximo"], needs_manual_review=nota["manual"],
            warnings_count=nota["advertencias"], auto_submitted_by_warnings=nota["auto"],
            graded_at=None if nota["manual"] else datetime.now(timezone.utc), profile_label=nota["perfil"],
        )
        respuestas = []
        for c in nota["calificadas"]:
            pregunta = c["pregunta"]
            respuesta = RespuestaExamen(
                id=str(uuid.uuid4()), submission_id=envio.id, question_id=pregunta.id, text_answer=c.get("texto"),
                points_awarded=c["puntos"], likert_value=c.get("likert"),
                best_option_index=c.get("mejor"), worst_option_index=c.get("peor"),
            )
            ops = opciones.get(pregunta.id, [])
            respuestas.append((respuesta, [OpcionSeleccionada(id=str(uuid.uuid4()), submission_answer_id=respuesta.id,
                                                              option_id=ops[i].id, option_index=i)
                                           for i in c["elegidos"] if 0 <= i < len(ops)]))
        # Resultado por rasgo (Mini-IPIP)
        rasgos = [RasgoEnvio(id=str(uuid.uuid4()), submission_id=envio.id, trait=r["trait"], label=r["label"],
                             score=r["score"], max_score=r["maxScore"], band=r["band"],
                             interpretation=r["interpretation"], sort_order=i)
                  for i, r in enumerate(nota["rasgos"])]
        PostulacionRepository.crear_envio(db, envio, respuestas, rasgos)
        return envio_completo(db, envio)

    @staticmethod
    def calificar_manual(db: Session, envio_id: str, entrada: CalificacionEntrada) -> dict:
        """El admin asigna puntos a mano."""
        envio = PostulacionRepository.get_envio(db, envio_id)
        if not envio:
            raise HTTPException(404, "No se encontró la entrega de evaluación.")
        preguntas = db.query(Pregunta).filter(Pregunta.exam_id == envio.exam_id).all()
        if psicometria.categoria_de(db.get(Examen, envio.exam_id), preguntas) != "standard":
            raise HTTPException(400, "Las pruebas psicométricas se califican automáticamente.")
        maximos = {p.id: p.points for p in preguntas}
        total = 0
        respuestas = PostulacionRepository.respuestas_de_envio(db, envio_id)
        for r in respuestas:
            propuesto = entrada.scores.get(r.question_id)
            if isinstance(propuesto, (int, float)) and not isinstance(propuesto, bool) and math.isfinite(propuesto):
                r.points_awarded = max(0, min(maximos.get(r.question_id, 0), redondear(propuesto)))
            total += r.points_awarded
        envio.total_score, envio.needs_manual_review, envio.graded_at = total, False, datetime.now(timezone.utc)
        PostulacionRepository.guardar(db, envio, *respuestas)
        return envio_completo(db, envio)


__all__ = ["ExamenService"]
