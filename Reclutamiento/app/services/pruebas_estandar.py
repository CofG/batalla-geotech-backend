"""Pruebas estándar presentes en TODAS las convocatorias (fase 7).

- Mini-IPIP: 20 afirmaciones en escala 1-5; se suman 4 ítems por rasgo (4-20).
- Evaluación de juicio situacional: 5 escenarios; en cada uno se elige la MEJOR y la PEOR
  acción. Cada elección suma 0, 1 o 2 puntos según la regla del documento (máximo 20).

Se guardan como exámenes normales (el frontend los muestra y envía sin cambios), con ids
fijos por convocatoria: std-ipip-<hash> y std-juicio-<hash>. RR. HH. no puede editarlos ni
borrarlos desde el editor: se recrean solos. El postulante no ve su resultado.
"""
import hashlib
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from Reclutamiento.app.models import Convocatoria, Examen, OpcionPregunta, PreguntaExamen

PREFIJO_IPIP = "std-ipip-"
PREFIJO_JUICIO = "std-juicio-"

LIKERT = [
    "1 - Totalmente en desacuerdo",
    "2 - En desacuerdo",
    "3 - Neutral",
    "4 - De acuerdo",
    "5 - Totalmente de acuerdo",
]

IPIP_ITEMS = [
    "Me enfado fácilmente.",
    "Soy extrovertido/a, sociable.",
    "Soy una persona confiable, cumplo con mis deberes.",
    "Tengo una imaginación activa.",
    "Me gusta cooperar con los demás.",
    "Me siento triste con frecuencia.",
    "Me gusta estar rodeado/a de gente.",
    "Soy meticuloso/a con los detalles.",
    "Tengo interés por ideas nuevas y diferentes.",
    "Confío en los demás.",
    "Me estreso con facilidad.",
    "Me siento cómodo/a hablando con la gente.",
    "Soy organizado/a y planificado/a.",
    "Tengo una mente abierta.",
    "Siento compasión por los demás.",
    "Me siento inseguro/a a menudo.",
    "Soy el alma de la fiesta.",
    "Termino lo que empiezo.",
    "Valoro la creatividad.",
    "Me preocupo por los sentimientos de los demás.",
]

RASGOS = [
    ("Neuroticismo", [1, 6, 11, 16], {
        "Bajo": "Mayor calma, tolerancia a la presión y estabilidad frente a contratiempos o críticas. "
                "Muy cerca de 4 puede reflejar poca reacción ante alertas o urgencias reales.",
        "Medio": "Equilibrio emocional habitual: se inquieta ante situaciones exigentes, pero suele "
                 "regularse y continuar con sus tareas.",
        "Alto": "Mayor reactividad emocional ante el estrés, la frustración o los cambios. Puede necesitar "
                "entornos más predecibles y ser más vulnerable al desgaste en roles de alta fricción.",
    }),
    ("Extraversión", [2, 7, 12, 17], {
        "Bajo": "Perfil más reservado, orientado al trabajo independiente o en grupos reducidos. "
                "No implica falta de capacidad social.",
        "Medio": "Punto intermedio flexible: interactúa cuando el trabajo lo exige y también valora "
                 "momentos de concentración a solas.",
        "Alto": "Perfil muy sociable, expresivo y energizado por el contacto con otras personas y las "
                "dinámicas grupales o de exposición pública.",
    }),
    ("Responsabilidad", [3, 8, 13, 18], {
        "Bajo": "Estilo más espontáneo y menos apegado a reglas y cronogramas. Conviene revisar cómo "
                "gestiona plazos, orden y seguimiento.",
        "Medio": "Cumplimiento funcional: organiza lo necesario y cierra tareas, combinando orden con "
                 "cierta flexibilidad.",
        "Alto": "Alta disciplina, orden, atención al detalle y constancia. Muy relevante en roles de "
                "precisión, cumplimiento normativo o autonomía operativa.",
    }),
    ("Apertura", [4, 9, 14, 19], {
        "Bajo": "Preferencia por lo conocido, lo práctico y los procedimientos establecidos.",
        "Medio": "Receptivo a ideas nuevas cuando ve utilidad concreta, sin perder los pies en la tierra.",
        "Alto": "Alta curiosidad, imaginación y disposición a explorar enfoques nuevos. Puede "
                "impacientarse si el puesto es muy repetitivo o rígido.",
    }),
    ("Amabilidad", [5, 10, 15, 20], {
        "Bajo": "Estilo más directo, independiente o escéptico; prioriza criterios propios antes que "
                "el consenso inmediato.",
        "Medio": "Trato cordial y colaborativo, con capacidad para marcar límites o defender un criterio.",
        "Alto": "Alta empatía, cooperación y sensibilidad hacia los demás. En extremo puede dificultar "
                "dar retroalimentación dura o decir \"no\".",
    }),
]

# Puntos de cada opción (A, B, C, D) al marcarla como MEJOR y como PEOR.
ESCENARIOS = [
    {
        "titulo": "Escenario 1: Resolución de conflictos interpersonales",
        "contexto": "Durante una reunión de coordinación, un colega de otra área cuestiona en voz alta y de "
                    "forma sarcástica la metodología de tu equipo frente a varias personas, diciendo que "
                    "\"siempre complican lo que es simple\". Sientes que el comentario es injusto y genera "
                    "tensión en la sala.",
        "opciones": [
            "A. Respondo con el mismo tono sarcástico señalando los errores que ha tenido su área "
            "últimamente para que vea cómo se siente.",
            "B. Mantengo la calma en la reunión, pido concretar qué parte de la metodología le genera dudas "
            "para revisarla con datos y propongo continuar el detalle en una reunión breve aparte si hace falta.",
            "C. Me desconecto de la conversación, dejo de participar el resto de la reunión y luego me quejo "
            "por privado con otros compañeros sobre su actitud.",
            "D. Interrumpo bruscamente y exijo que se disculpe en ese momento antes de seguir hablando del tema.",
        ],
        "mejor": [0, 2, 0, 0],
        "peor": [2, 0, 1, 1],
    },
    {
        "titulo": "Escenario 2: Gestión del tiempo, transparencia y cierre de tareas",
        "contexto": "Llega tu hora de salida y aún te falta terminar una tarea importante que debía quedar "
                    "lista hoy, porque te tomó más tiempo de lo previsto. Tu líder te escribe pidiendo que te "
                    "quedes un rato más para cerrarla hoy mismo, pero sabes que en la empresa esas horas "
                    "adicionales no son remuneradas ni compensadas.",
        "opciones": [
            "A. Le indico con claridad cuánto tiempo real me falta; si es un cierre breve (15-20 minutos), lo "
            "termino para cumplir con lo acordado; si requiere mucho más tiempo, le muestro el avance logrado "
            "y propongo cerrarlo a primera hora mañana.",
            "B. Acepto quedarme el tiempo que haga falta hasta dejarlo al 100 % hoy mismo, sin cuestionar el "
            "horario, para demostrar compromiso y evitar dar explicaciones sobre por qué no alcancé a terminarlo.",
            "C. Le agradezco la confianza, le explico amablemente que por compromisos personales debo retirarme "
            "a mi hora y le aseguro que mañana temprano retomaré la tarea como primera prioridad.",
            "D. Envío de inmediato lo que tengo avanzado hasta ese momento para cumplir con la entrega dentro "
            "de mi horario, dejando pendientes los últimos ajustes para revisarlos al día siguiente.",
        ],
        "mejor": [2, 1, 0, 0],
        "peor": [0, 0, 1, 2],
    },
    {
        "titulo": "Escenario 3: Instrucción urgente con datos incompletos",
        "contexto": "Faltan 40 minutos para una reunión clave y te piden enviar de urgencia un reporte "
                    "actualizado. Al revisarlo, notas que faltan un par de cifras recientes y que el criterio "
                    "de cálculo no está del todo claro.",
        "opciones": [
            "A. Le escribo rápido al solicitante para pedir que me confirme cómo calcular esos datos antes de "
            "mandarlo, aunque eso me quite unos minutos y retrase el envío.",
            "B. Mando el reporte a tiempo usando el criterio habitual de otras entregas y aclaro en el mensaje "
            "que dos cifras están sujetas a confirmación.",
            "C. Ajusto las cifras faltantes con una estimación razonable según el historial para entregar el "
            "reporte completo antes de la reunión.",
            "D. Le indico que no puedo enviarlo hasta que me pasen los datos completos, porque mandar "
            "información a medias puede generar confusión.",
        ],
        "mejor": [1, 2, 0, 0],
        "peor": [0, 0, 2, 1],
    },
    {
        "titulo": "Escenario 4: Iniciativa, carga extra y negativa de aumento",
        "contexto": "Desde hace meses asumiste por iniciativa tareas adicionales que no estaban en tu rol, y "
                    "el área ya cuenta con ellas como parte del día a día. Pides un ajuste salarial por ese "
                    "mayor aporte, pero tu líder te explica que por políticas y presupuesto actuales no es "
                    "posible darte un aumento.",
        "opciones": [
            "A. Le pido revisar juntos qué tareas extra puedo ir transfiriendo o pausando para concentrarme en "
            "las funciones de mi puesto y mi sueldo actual.",
            "B. Lo entiendo, no digo nada más y sigo cubriendo esas tareas adicionales como hasta ahora para "
            "no generar incomodidad.",
            "C. Le comento que sin ese ajuste me enfocaré solo en las tareas de mi rol actual y dejo de hacer "
            "las adicionales desde hoy, sin revisar cómo quedan.",
            "D. Agradezco la respuesta y le pregunto qué criterios o metas concretas se toman en cuenta más "
            "adelante para evaluar un cambio salarial.",
        ],
        "mejor": [2, 0, 0, 1],
        "peor": [0, 1, 2, 0],
    },
    {
        "titulo": "Escenario 5: Ambigüedad de reporte y dos referentes en el inicio",
        "contexto": "Llevas pocos días en el puesto y aún no te han dejado claro a quién debes reportar tus "
                    "avances ni cuáles son tus funciones principales. En el día a día recibes indicaciones de "
                    "dos personas distintas que parecen tener peso en el área y te piden cosas con urgencia.",
        "opciones": [
            "A. Le escribo a la persona que figura como mi jefatura directa para pedirle una breve alineación "
            "y confirmar a quién debo enviar mis avances y cómo ordenar las prioridades de ambos.",
            "B. Envío mis avances a ambas personas por separado cada vez que hago algo, para que las dos estén "
            "al tanto y no se sientan excluidas.",
            "C. Avanzo primero con lo que me pida quien parezca más apurado en el momento y espero a que me "
            "aclaren solos el tema del reporte más adelante.",
            "D. Les pregunto a los dos juntos en el mismo chat o reunión quién es el que manda al final para "
            "no perder el tiempo con pedidos cruzados.",
        ],
        "mejor": [2, 1, 0, 0],
        "peor": [0, 0, 1, 2],
    },
]

NIVELES_JUICIO = [
    (15, "Alto criterio situacional", "Responde con asertividad, transparencia, orden operativo y buen manejo "
                                     "de límites o ambigüedad en la mayoría de escenarios."),
    (9, "Criterio intermedio / mixto", "Acertó en varios escenarios, pero muestra vacíos puntuales (priorizar "
                                       "velocidad sobre validación, evitar aclarar expectativas o ceder en silencio)."),
    (0, "Riesgo / baja alineación", "Tiende a respuestas reactivas, poco transparentes o que generan fricción o "
                                    "retrabajo; conviene profundizar estos puntos en la entrevista."),
]

AVISO_IPIP = "Cuestionario orientativo; no sustituye una evaluación clínica."


# ---------- Identificadores ----------

def _hash(vacancy_id: str) -> str:
    return hashlib.sha1(vacancy_id.encode("utf-8")).hexdigest()[:24]


def ids_examenes(vacancy_id: str) -> tuple[str, str]:
    h = _hash(vacancy_id)
    return PREFIJO_IPIP + h, PREFIJO_JUICIO + h


def tipo(exam_id: str | None) -> str | None:
    if not isinstance(exam_id, str):
        return None
    if exam_id.startswith(PREFIJO_IPIP):
        return "ipip"
    if exam_id.startswith(PREFIJO_JUICIO):
        return "juicio"
    return None


def es_estandar(exam_id: str | None) -> bool:
    return tipo(exam_id) is not None


def _numero(question_id: str) -> int | None:
    m = re.search(r"-q(\d+)$", question_id or "")
    return int(m.group(1)) if m else None


# ---------- Definición de las preguntas ----------

def _definicion(kind: str) -> dict:
    if kind == "ipip":
        return {
            "title": "Mini-IPIP - Cuestionario de Personalidad",
            "description": "Indica en qué medida estás de acuerdo con cada afirmación (1 = Totalmente en "
                           "desacuerdo, 5 = Totalmente de acuerdo). No hay respuestas correctas ni incorrectas.",
            "sort_order": 900,
            "questions": [{"text": t, "points": 5, "options": LIKERT, "correct": []} for t in IPIP_ITEMS],
        }
    questions = []
    for esc in ESCENARIOS:
        base = f"{esc['titulo']}. {esc['contexto']}"
        for clave, etiqueta in (("mejor", "MEJOR"), ("peor", "PEOR")):
            pesos = esc[clave]
            questions.append({
                "text": f"{base} ¿Cuál sería la {etiqueta} forma de actuar?",
                "points": 2, "options": esc["opciones"], "correct": [i for i, p in enumerate(pesos) if p == 2],
            })
    return {
        "title": "Evaluación de Juicio Situacional",
        "description": "Lee cada escenario y elige, en preguntas separadas, la MEJOR y la PEOR forma de actuar.",
        "sort_order": 901,
        "questions": questions,
    }


def asegurar(db: Session, vacancy_id: str) -> None:
    """Crea las pruebas estándar de la convocatoria si faltan. No hace commit."""
    for exam_id in ids_examenes(vacancy_id):
        if db.get(Examen, exam_id) is not None:
            continue
        d = _definicion(tipo(exam_id))
        db.add(Examen(id=exam_id, vacancy_id=vacancy_id, title=d["title"], description=d["description"],
                      is_enabled=True, sort_order=d["sort_order"]))
        db.flush()
        for n, q in enumerate(d["questions"], start=1):
            qid = f"{exam_id}-q{n:02d}"
            db.add(PreguntaExamen(id=qid, exam_id=exam_id, text=q["text"], type="single_choice",
                                  points=q["points"], sort_order=n - 1))
            db.flush()
            db.add_all([OpcionPregunta(id=str(uuid.uuid4()), question_id=qid, label=label,
                                       is_correct=i in q["correct"], sort_order=i)
                        for i, label in enumerate(q["options"])])
        db.flush()


def asegurar_todas(db: Session) -> int:
    """Agrega las pruebas a las convocatorias que no las tengan. Devuelve cuántas se completaron."""
    faltan = 0
    for vacancy_id in db.scalars(select(Convocatoria.id)).all():
        ipip_id, juicio_id = ids_examenes(vacancy_id)
        if db.get(Examen, ipip_id) is None or db.get(Examen, juicio_id) is None:
            asegurar(db, vacancy_id)
            faltan += 1
    db.commit()
    return faltan


# ---------- Calificación ----------

def puntos(exam_id: str, question_id: str, seleccion: list[int]) -> int:
    """Puntaje de una pregunta de selección única de una prueba estándar."""
    kind, n = tipo(exam_id), _numero(question_id)
    if kind is None or n is None or len(seleccion) != 1:
        return 0
    idx = seleccion[0]
    if kind == "ipip":
        return idx + 1 if 0 <= idx < 5 and 1 <= n <= 20 else 0
    esc_idx, clave = (n - 1) // 2, ("mejor" if n % 2 == 1 else "peor")
    if not (0 <= esc_idx < len(ESCENARIOS)) or not (0 <= idx < 4):
        return 0
    return ESCENARIOS[esc_idx][clave][idx]


def _nivel_ipip(score: int) -> str:
    return "Bajo" if score <= 8 else ("Medio" if score <= 14 else "Alto")


def resultado_ipip(respuestas: list[dict]) -> dict:
    valor: dict[int, int] = {}
    for a in respuestas:
        n, sel = _numero(a.get("questionId", "")), a.get("selectedOptionIndexes") or []
        if n and len(sel) == 1 and 0 <= sel[0] < 5:
            valor[n] = sel[0] + 1
    rasgos = []
    for nombre, items, textos in RASGOS:
        completo = all(i in valor for i in items)
        score = sum(valor.get(i, 0) for i in items)
        nivel = _nivel_ipip(score) if completo else None
        rasgos.append({"rasgo": nombre, "items": items, "puntaje": score, "minimo": 4, "maximo": 20,
                       "nivel": nivel, "interpretacion": textos[nivel] if nivel else "Respuestas incompletas."})
    return {"respondidas": len(valor), "total": 20, "rasgos": rasgos, "aviso": AVISO_IPIP}


def resultado_juicio(respuestas: list[dict]) -> dict:
    elegido: dict[int, int] = {}
    for a in respuestas:
        n, sel = _numero(a.get("questionId", "")), a.get("selectedOptionIndexes") or []
        if n and len(sel) == 1:
            elegido[n] = sel[0]
    letras = "ABCD"
    escenarios, total = [], 0
    for i, esc in enumerate(ESCENARIOS):
        mejor, peor = elegido.get(2 * i + 1), elegido.get(2 * i + 2)
        pm = esc["mejor"][mejor] if mejor is not None and 0 <= mejor < 4 else 0
        pp = esc["peor"][peor] if peor is not None and 0 <= peor < 4 else 0
        total += pm + pp
        escenarios.append({
            "escenario": esc["titulo"],
            "mejor": letras[mejor] if mejor is not None and 0 <= mejor < 4 else None,
            "peor": letras[peor] if peor is not None and 0 <= peor < 4 else None,
            "puntos": pm + pp, "maximo": 4,
        })
    nivel, descripcion = next((nv, ds) for minimo, nv, ds in NIVELES_JUICIO if total >= minimo)
    return {"puntaje": total, "maximo": 20, "nivel": nivel, "descripcion": descripcion, "escenarios": escenarios}


def ocultar_resultado(entrega: dict) -> dict:
    """Entrega de prueba estándar sin puntajes (para el postulante)."""
    if not es_estandar(entrega.get("examId")):
        return entrega
    return {**entrega, "totalScore": 0, "maxScore": 0,
            "answers": [{**a, "pointsAwarded": 0} for a in entrega.get("answers") or []]}
