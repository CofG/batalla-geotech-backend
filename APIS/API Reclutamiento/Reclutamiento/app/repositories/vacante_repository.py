# Consultas de vacantes y exámenes.
import uuid
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from Reclutamiento.app.models.examen import Examen, Opcion, Pregunta
from Reclutamiento.app.models.vacante import (
    RequisitoMedicion, Vacante, VacanteBeneficio, VacanteDocumento, VacanteEtapa, VacanteRequisito,
)

CATEGORIAS = ("standard", "mini_ipip", "situational_judgment")
RASGOS = ("neuroticism", "extraversion", "conscientiousness", "openness", "agreeableness")

ERROR_CON_RESPUESTAS = (
    "No se puede quitar una evaluación, pregunta u opción que ya tiene respuestas de postulantes."
)


def id_libre(db: Session, modelo, id_propuesto: str | None, dueno: dict) -> str:
    """Usa el id recibido o genera uno nuevo."""
    id_propuesto = (id_propuesto or "").strip()
    if id_propuesto:
        existente = db.get(modelo, id_propuesto)
        if not existente or all(getattr(existente, k) == v for k, v in dueno.items()):
            return id_propuesto
    return str(uuid.uuid4())


# Puntos de la clave para una opción (0 a 2); None si no se configuró
def punto_clave(puntos: dict | None, indice: int) -> int | None:
    if puntos is None:
        return None
    return max(0, min(2, int(puntos.get(indice) or 0)))


# Agrupa filas por un campo
def agrupar(filas, campo: str) -> dict:
    grupos = defaultdict(list)
    for fila in filas:
        grupos[getattr(fila, campo)].append(fila)
    return grupos


class VacanteRepository:
    @staticmethod
    def get_all(db: Session, solo_activas: bool) -> list[Vacante]:
        consulta = db.query(Vacante)
        if solo_activas:
            consulta = consulta.filter(Vacante.status == "activa")
        return consulta.order_by(Vacante.created_at.desc()).all()

    @staticmethod
    def get_by_id(db: Session, vacancy_id: str) -> Vacante | None:
        return db.get(Vacante, vacancy_id)

    @staticmethod
    def get_hijos(db: Session, ids: list[str]) -> dict:
        """Listas y exámenes de varias vacantes."""
        def de(modelo):
            return agrupar(db.query(modelo).filter(modelo.vacancy_id.in_(ids)).order_by(modelo.sort_order).all(), "vacancy_id")

        examenes = db.query(Examen).filter(Examen.vacancy_id.in_(ids)).order_by(Examen.sort_order, Examen.created_at).all()
        preguntas = db.query(Pregunta).filter(Pregunta.exam_id.in_([e.id for e in examenes] or [""])).order_by(Pregunta.sort_order).all()
        opciones = db.query(Opcion).filter(Opcion.question_id.in_([p.id for p in preguntas] or [""])).order_by(Opcion.sort_order).all()
        return {
            "requisitos": de(VacanteRequisito), "beneficios": de(VacanteBeneficio), "etapas": de(VacanteEtapa),
            "documentos": de(VacanteDocumento), "mediciones": de(RequisitoMedicion),
            "examenes": agrupar(examenes, "vacancy_id"), "preguntas": agrupar(preguntas, "exam_id"),
            "opciones": agrupar(opciones, "question_id"),
        }

    @staticmethod
    def reemplazar_lista(db: Session, modelo, vacancy_id: str, filas: list[dict]) -> None:
        """Reemplaza una lista de la vacante."""
        db.query(modelo).filter(modelo.vacancy_id == vacancy_id).delete(synchronize_session=False)
        for orden, datos in enumerate(filas):
            datos["id"] = id_libre(db, modelo, datos.get("id"), {"vacancy_id": vacancy_id})
            db.add(modelo(vacancy_id=vacancy_id, sort_order=orden, **datos))
        db.flush()

    @staticmethod
    def sincronizar_examenes(db: Session, vacancy_id: str, examenes: list) -> None:
        """Actualiza exámenes sin perder respuestas ya enviadas."""
        actuales = {e.id: e for e in db.query(Examen).filter(Examen.vacancy_id == vacancy_id)}
        conservados = set()
        for orden, ex in enumerate(examenes):
            examen_id = id_libre(db, Examen, ex.id, {"vacancy_id": vacancy_id})
            examen = actuales.get(examen_id) or Examen(id=examen_id, vacancy_id=vacancy_id)
            examen.title = ex.title.strip() or f"Evaluación {orden + 1}"
            examen.description = (ex.description or "").strip() or None
            examen.is_enabled = ex.isEnabled if isinstance(ex.isEnabled, bool) else True
            examen.category = ex.examCategory if ex.examCategory in CATEGORIAS else None
            examen.sort_order = orden
            db.add(examen)
            db.flush()
            conservados.add(examen_id)
            VacanteRepository._sincronizar_preguntas(db, examen_id, ex.questions)

        for examen_id, examen in actuales.items():
            if examen_id not in conservados:
                db.delete(examen)
        db.flush()

    @staticmethod
    def _sincronizar_preguntas(db: Session, examen_id: str, preguntas: list) -> None:
        actuales = {p.id: p for p in db.query(Pregunta).filter(Pregunta.exam_id == examen_id)}
        conservadas = set()
        for orden, p in enumerate(preguntas):
            pregunta_id = id_libre(db, Pregunta, p.id, {"exam_id": examen_id})
            pregunta = actuales.get(pregunta_id) or Pregunta(id=pregunta_id, exam_id=examen_id)
            pregunta.text = p.text.strip() or "Pregunta sin texto"
            pregunta.type = p.type or "open_text"
            pregunta.points = max(1, int(p.points or 10))
            pregunta.trait = p.trait if p.trait in RASGOS else None
            pregunta.sort_order = orden
            db.add(pregunta)
            db.flush()
            conservadas.add(pregunta_id)

            # Opciones por posición
            etiquetas = (p.options or []) if pregunta.type != "open_text" else []
            correctas = set(p.correctOptionIndexes or [])
            existentes = db.query(Opcion).filter(Opcion.question_id == pregunta_id).order_by(Opcion.sort_order).all()
            for i, etiqueta in enumerate(etiquetas):
                opcion = existentes[i] if i < len(existentes) else Opcion(id=str(uuid.uuid4()), question_id=pregunta_id)
                opcion.label = etiqueta.strip() or f"Opción {i + 1}"
                opcion.is_correct = i in correctas
                # Clave MEJOR / PEOR (0 a 2)
                opcion.best_points = punto_clave(p.bestPoints, i)
                opcion.worst_points = punto_clave(p.worstPoints, i)
                opcion.sort_order = i
                db.add(opcion)
            for sobrante in existentes[len(etiquetas):]:
                db.delete(sobrante)

        for pregunta_id, pregunta in actuales.items():
            if pregunta_id not in conservadas:
                db.delete(pregunta)

    @staticmethod
    def en_transaccion(db: Session, cambios) -> None:
        """Aplica todo o nada."""
        try:
            cambios()
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, ERROR_CON_RESPUESTAS)

    @staticmethod
    def delete(db: Session, vacante: Vacante) -> None:
        # Borra en cascada
        db.delete(vacante)
        db.commit()


__all__ = ["VacanteRepository"]
