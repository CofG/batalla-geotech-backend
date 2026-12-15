"""Acceso a datos de convocatorias, exámenes y plantillas (equivale a la parte de
convocatorias de backend/repositories/recruitmentRepository.ts).

Las funciones que escriben NO hacen commit: el servicio confirma o revierte toda la
operación junta (una sola transacción).
"""
import uuid
from collections import defaultdict

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from Reclutamiento.app.core.http import now_utc
from Reclutamiento.app.models import (
    BeneficioConvocatoria,
    Convocatoria,
    DocumentoRequerido,
    EtapaConvocatoria,
    Examen,
    OpcionMarcada,
    OpcionPregunta,
    PlantillaConvocatoria,
    Postulacion,
    PreguntaExamen,
    RequisitoConvocatoria,
    RequisitoMedicion,
    RespuestaEntrega,
    EntregaExamen,
)
from Reclutamiento.app.schemas.convocatoria import convocatoria_salida, examen_salida, pregunta_salida
from Reclutamiento.app.services import pruebas_estandar
from Reclutamiento.app.services.reglas import VALID_QUESTION_TYPES, strings, to_int

_CHUNK = 1000  # SQL Server admite ~2100 parámetros por consulta


def _new_id() -> str:
    return str(uuid.uuid4())


def _select_in(db: Session, model, column, ids: list[str], *order_by) -> list:
    """SELECT ... WHERE columna IN (ids), en tandas para no pasar el límite de parámetros."""
    result = []
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), _CHUNK):
        stmt = select(model).where(column.in_(ids[i:i + _CHUNK]))
        if order_by:
            stmt = stmt.order_by(*order_by)
        result.extend(db.scalars(stmt).all())
    if order_by and len(ids) > _CHUNK:
        key = order_by[0]
        result.sort(key=lambda r: getattr(r, key.key))
    return result


def _group(items: list, attr: str) -> dict[str, list]:
    grouped: dict[str, list] = defaultdict(list)
    for item in items:
        grouped[getattr(item, attr)].append(item)
    return grouped


class ConvocatoriaRepository:
    # ---------- Lectura ----------

    @staticmethod
    def list_vacancies(db: Session, only_active: bool) -> list[Convocatoria]:
        stmt = select(Convocatoria)
        if only_active:
            stmt = stmt.where(Convocatoria.status == "activa")
        return list(db.scalars(stmt.order_by(Convocatoria.created_at.desc())).all())

    @staticmethod
    def get_vacancy(db: Session, vacancy_id: str, lock: bool = False) -> Convocatoria | None:
        stmt = select(Convocatoria).where(Convocatoria.id == vacancy_id)
        if lock:
            stmt = stmt.with_for_update()
        return db.scalars(stmt).first()

    @staticmethod
    def hydrate_exams(db: Session, vacancy_ids: list[str], include_correct: bool) -> dict[str, list[dict]]:
        result: dict[str, list[dict]] = defaultdict(list)
        if not vacancy_ids:
            return result
        exams = _select_in(db, Examen, Examen.vacancy_id, vacancy_ids, Examen.sort_order, Examen.created_at)
        if not exams:
            return result
        questions = _select_in(db, PreguntaExamen, PreguntaExamen.exam_id, [e.id for e in exams],
                               PreguntaExamen.sort_order)
        options = _select_in(db, OpcionPregunta, OpcionPregunta.question_id, [q.id for q in questions],
                             OpcionPregunta.sort_order)
        options_by_q = _group(options, "question_id")
        questions_by_exam: dict[str, list[dict]] = defaultdict(list)
        for q in questions:
            questions_by_exam[q.exam_id].append(pregunta_salida(q, options_by_q.get(q.id, []), include_correct))
        for ex in exams:
            result[ex.vacancy_id].append(examen_salida(ex, questions_by_exam.get(ex.id, [])))
        return result

    @staticmethod
    def hydrate(db: Session, vacancies: list[Convocatoria], include_correct: bool) -> list[dict]:
        if not vacancies:
            return []
        ids = [v.id for v in vacancies]
        req = _group(_select_in(db, RequisitoConvocatoria, RequisitoConvocatoria.vacancy_id, ids,
                                RequisitoConvocatoria.sort_order), "vacancy_id")
        ben = _group(_select_in(db, BeneficioConvocatoria, BeneficioConvocatoria.vacancy_id, ids,
                                BeneficioConvocatoria.sort_order), "vacancy_id")
        stg = _group(_select_in(db, EtapaConvocatoria, EtapaConvocatoria.vacancy_id, ids,
                                EtapaConvocatoria.sort_order), "vacancy_id")
        doc = _group(_select_in(db, DocumentoRequerido, DocumentoRequerido.vacancy_id, ids,
                                DocumentoRequerido.sort_order), "vacancy_id")
        mea = _group(_select_in(db, RequisitoMedicion, RequisitoMedicion.vacancy_id, ids,
                                RequisitoMedicion.sort_order), "vacancy_id")
        exams = ConvocatoriaRepository.hydrate_exams(db, ids, include_correct)
        return [
            convocatoria_salida(v, {
                "requisitos": req.get(v.id, []), "beneficios": ben.get(v.id, []), "etapas": stg.get(v.id, []),
                "documentos": doc.get(v.id, []), "mediciones": mea.get(v.id, []),
            }, exams.get(v.id, []))
            for v in vacancies
        ]

    @staticmethod
    def find_application(db: Session, vacancy_id: str, candidate_id: str) -> Postulacion | None:
        return db.scalars(select(Postulacion).where(
            Postulacion.vacancy_id == vacancy_id, Postulacion.candidate_id == candidate_id)).first()

    # ---------- Borrados que SQL Server no hace en cascada ----------

    @staticmethod
    def delete_questions(db: Session, question_ids: list[str]) -> None:
        """Borra preguntas y lo que depende de ellas (respuestas y opciones elegidas)."""
        for i in range(0, len(question_ids), _CHUNK):
            ids = question_ids[i:i + _CHUNK]
            opt_ids = select(OpcionPregunta.id).where(OpcionPregunta.question_id.in_(ids))
            db.execute(update(OpcionMarcada).where(OpcionMarcada.option_id.in_(opt_ids)).values(option_id=None))
            db.execute(delete(RespuestaEntrega).where(RespuestaEntrega.question_id.in_(ids)))
            db.execute(delete(PreguntaExamen).where(PreguntaExamen.id.in_(ids)))

    @staticmethod
    def delete_exams(db: Session, exam_ids: list[str]) -> None:
        """Borra exámenes con sus entregas, respuestas y preguntas."""
        for i in range(0, len(exam_ids), _CHUNK):
            ids = exam_ids[i:i + _CHUNK]
            db.execute(delete(EntregaExamen).where(EntregaExamen.exam_id.in_(ids)))
            q_ids = select(PreguntaExamen.id).where(PreguntaExamen.exam_id.in_(ids))
            opt_ids = select(OpcionPregunta.id).where(OpcionPregunta.question_id.in_(q_ids))
            db.execute(update(OpcionMarcada).where(OpcionMarcada.option_id.in_(opt_ids)).values(option_id=None))
            db.execute(delete(RespuestaEntrega).where(RespuestaEntrega.question_id.in_(q_ids)))
            db.execute(delete(Examen).where(Examen.id.in_(ids)))

    # ---------- Escritura ----------

    @staticmethod
    def sync_exams(db: Session, vacancy_id: str, exams: list) -> None:
        """Sincroniza los exámenes SIN perder lo ya rendido:
        los que siguen se actualizan, los nuevos se insertan y solo se borran los que RR. HH. quitó."""
        existing_exam_ids = set(db.scalars(select(Examen.id).where(Examen.vacancy_id == vacancy_id)).all())
        # Las pruebas estándar (Mini-IPIP y juicio) no se editan ni se borran desde el editor.
        kept_exam_ids: set[str] = {i for i in existing_exam_ids if pruebas_estandar.es_estandar(i)}
        exams = [ex for ex in exams if not (isinstance(ex, dict) and pruebas_estandar.es_estandar(ex.get("id")))]

        for ex_idx, ex in enumerate(exams):
            ex = ex if isinstance(ex, dict) else {}
            requested = ex.get("id").strip() if isinstance(ex.get("id"), str) else ""
            is_existing = bool(requested and requested in existing_exam_ids)
            title = ex.get("title").strip() if isinstance(ex.get("title"), str) else ""
            desc = ex.get("description").strip() if isinstance(ex.get("description"), str) else ""
            values = dict(
                title=(title or f"Evaluación {ex_idx + 1}")[:200],
                description=desc[:5000] or None,
                is_enabled=ex["isEnabled"] if isinstance(ex.get("isEnabled"), bool) else True,
                sort_order=ex_idx,
            )
            if is_existing:
                exam_id = requested
                db.execute(update(Examen).where(Examen.id == exam_id).values(**values))
            else:
                exam_id = requested or _new_id()
                # Si el id ya pertenece a OTRA convocatoria (o se repite), se genera uno nuevo.
                if requested and db.get(Examen, requested) is not None:
                    exam_id = _new_id()
                db.add(Examen(id=exam_id, vacancy_id=vacancy_id, **values))
                db.flush()
            kept_exam_ids.add(exam_id)

            existing_q = set(db.scalars(select(PreguntaExamen.id).where(PreguntaExamen.exam_id == exam_id)).all()) \
                if is_existing else set()
            kept_q: set[str] = set()
            questions = ex.get("questions") if isinstance(ex.get("questions"), list) else []
            for q_idx, q in enumerate(questions):
                q = q if isinstance(q, dict) else {}
                q_requested = q.get("id").strip() if isinstance(q.get("id"), str) else ""
                q_type = q.get("type") if q.get("type") in VALID_QUESTION_TYPES else "open_text"
                q_text = q.get("text").strip() if isinstance(q.get("text"), str) else ""
                q_values = dict(
                    text=(q_text or "Pregunta sin texto")[:5000],
                    type=q_type,
                    points=max(1, min(1000, to_int(q.get("points") or 10, 10))),
                    sort_order=q_idx,
                )
                if q_requested and q_requested in existing_q and q_requested not in kept_q:
                    question_id = q_requested
                    db.execute(update(PreguntaExamen).where(PreguntaExamen.id == question_id).values(**q_values))
                    # Las opciones se recrean; las respuestas guardan el índice elegido (option_index).
                    opt_ids = select(OpcionPregunta.id).where(OpcionPregunta.question_id == question_id)
                    db.execute(update(OpcionMarcada).where(OpcionMarcada.option_id.in_(opt_ids)).values(option_id=None))
                    db.execute(delete(OpcionPregunta).where(OpcionPregunta.question_id == question_id))
                else:
                    question_id = q_requested or _new_id()
                    if q_requested and db.get(PreguntaExamen, q_requested) is not None:
                        question_id = _new_id()
                    db.add(PreguntaExamen(id=question_id, exam_id=exam_id, **q_values))
                    db.flush()
                kept_q.add(question_id)

                options = q.get("options") if isinstance(q.get("options"), list) else []
                correct = set(q.get("correctOptionIndexes") or []) if isinstance(q.get("correctOptionIndexes"), list) else set()
                if options and q_type != "open_text":
                    db.add_all([
                        OpcionPregunta(
                            id=_new_id(), question_id=question_id,
                            label=(str(label if label is not None else "").strip() or f"Opción {o_idx + 1}")[:1000],
                            is_correct=o_idx in correct, sort_order=o_idx)
                        for o_idx, label in enumerate(options)
                    ])
                    db.flush()

            ConvocatoriaRepository.delete_questions(db, [i for i in existing_q if i not in kept_q])

        ConvocatoriaRepository.delete_exams(db, [i for i in existing_exam_ids if i not in kept_exam_ids])
        pruebas_estandar.asegurar(db, vacancy_id)

    @staticmethod
    def replace_children(db: Session, vacancy_id: str, payload: dict, stages: list[str] | None) -> None:
        """Reemplaza requisitos, beneficios, etapas, documentos, mediciones y exámenes enviados."""
        if isinstance(payload.get("requirements"), list):
            db.execute(delete(RequisitoConvocatoria).where(RequisitoConvocatoria.vacancy_id == vacancy_id))
            db.add_all([RequisitoConvocatoria(id=_new_id(), vacancy_id=vacancy_id, text=t, sort_order=i)
                        for i, t in enumerate(strings(payload["requirements"]))])
        if isinstance(payload.get("benefits"), list):
            db.execute(delete(BeneficioConvocatoria).where(BeneficioConvocatoria.vacancy_id == vacancy_id))
            db.add_all([BeneficioConvocatoria(id=_new_id(), vacancy_id=vacancy_id, text=t, sort_order=i)
                        for i, t in enumerate(strings(payload["benefits"]))])
        if stages:
            db.execute(delete(EtapaConvocatoria).where(EtapaConvocatoria.vacancy_id == vacancy_id))
            db.add_all([EtapaConvocatoria(id=_new_id(), vacancy_id=vacancy_id, name=n, sort_order=i,
                                          is_base_stage=i < 2) for i, n in enumerate(stages)])
        if isinstance(payload.get("requiredDocuments"), list):
            db.execute(delete(DocumentoRequerido).where(DocumentoRequerido.vacancy_id == vacancy_id))
            docs = [d for d in payload["requiredDocuments"]
                    if isinstance(d, dict) and isinstance(d.get("name"), str) and d["name"].strip()]
            db.add_all([DocumentoRequerido(
                id=(d.get("id").strip() if isinstance(d.get("id"), str) else "") or _new_id(),
                vacancy_id=vacancy_id, name=d["name"].strip(), is_mandatory=bool(d.get("isMandatory")),
                sort_order=i) for i, d in enumerate(docs)])
        if isinstance(payload.get("measurementRequirements"), list):
            db.execute(delete(RequisitoMedicion).where(RequisitoMedicion.vacancy_id == vacancy_id))
            meas = [m for m in payload["measurementRequirements"]
                    if isinstance(m, dict) and isinstance(m.get("skillName"), str) and m["skillName"].strip()]
            db.add_all([RequisitoMedicion(
                id=(m.get("id").strip() if isinstance(m.get("id"), str) else "") or _new_id(),
                vacancy_id=vacancy_id, skill_name=m["skillName"].strip(),
                category=m.get("category") if isinstance(m.get("category"), str) and m.get("category") else "tecnica",
                description=(m.get("description").strip() if isinstance(m.get("description"), str) else "") or None,
                min_score_expected=max(0, min(5, to_int(m.get("minScoreExpected", 3), 3))),
                is_mandatory=bool(m.get("isMandatory")), sort_order=i) for i, m in enumerate(meas)])
        db.flush()
        if isinstance(payload.get("exams"), list):
            ConvocatoriaRepository.sync_exams(db, vacancy_id, payload["exams"])
        pruebas_estandar.asegurar(db, vacancy_id)

    @staticmethod
    def insert_vacancy(db: Session, values: dict, payload: dict, stages: list[str]) -> None:
        db.add(Convocatoria(**values))
        db.flush()
        ConvocatoriaRepository.replace_children(db, values["id"], payload, stages)

    @staticmethod
    def delete_vacancy(db: Session, vacancy_id: str) -> bool:
        exam_ids = list(db.scalars(select(Examen.id).where(Examen.vacancy_id == vacancy_id)).all())
        ConvocatoriaRepository.delete_exams(db, exam_ids)
        return db.execute(delete(Convocatoria).where(Convocatoria.id == vacancy_id)).rowcount > 0

    # ---------- Plantillas ----------

    @staticmethod
    def list_templates(db: Session) -> list[PlantillaConvocatoria]:
        return list(db.scalars(select(PlantillaConvocatoria).order_by(PlantillaConvocatoria.created_at.desc())).all())

    @staticmethod
    def get_template(db: Session, template_id: str) -> PlantillaConvocatoria | None:
        return db.get(PlantillaConvocatoria, template_id)

    @staticmethod
    def insert_template(db: Session, values: dict) -> PlantillaConvocatoria:
        tpl = PlantillaConvocatoria(**values)
        db.add(tpl)
        db.flush()
        return tpl

    @staticmethod
    def update_template(db: Session, tpl: PlantillaConvocatoria, values: dict) -> PlantillaConvocatoria:
        for key, value in values.items():
            setattr(tpl, key, value)
        tpl.updated_at = now_utc()
        db.flush()
        return tpl

    @staticmethod
    def delete_template(db: Session, template_id: str) -> bool:
        return db.execute(delete(PlantillaConvocatoria).where(PlantillaConvocatoria.id == template_id)).rowcount > 0


__all__ = ["ConvocatoriaRepository"]
