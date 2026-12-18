# Cálculo de Mini-IPIP y Juicio Situacional.
import re
import unicodedata

from fastapi import HTTPException

# ---------- Detección ----------

def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return re.sub(r"^\d+[.)]\s*", "", texto).strip()


def categoria_de(examen, preguntas) -> str:
    """standard | mini_ipip | situational_judgment"""
    if examen.category in ("mini_ipip", "situational_judgment"):
        return examen.category
    nombre = _normalizar(f"{examen.id} {examen.title}")
    if re.search(r"mini[-\s]?ipip", nombre):
        return "mini_ipip"
    if "juicio situacional" in nombre or "situational judgment" in nombre:
        return "situational_judgment"
    if preguntas and all(p.trait for p in preguntas):
        return "mini_ipip"
    return "standard"


# ---------- Mini-IPIP ----------

RASGOS = ["neuroticism", "extraversion", "conscientiousness", "openness", "agreeableness"]
ETIQUETAS = {
    "neuroticism": "Neuroticismo", "extraversion": "Extraversión", "conscientiousness": "Responsabilidad",
    "openness": "Apertura", "agreeableness": "Amabilidad",
}
INTERPRETACIONES = {
    "neuroticism": {
        "Bajo": "Mayor estabilidad emocional y menor tendencia a preocuparse.",
        "Medio": "Respuesta emocional variable según el contexto.",
        "Alto": "Mayor sensibilidad emocional y tendencia a experimentar tensión.",
    },
    "extraversion": {
        "Bajo": "Preferencia orientativa por entornos más tranquilos o íntimos.",
        "Medio": "Equilibrio orientativo entre interacción y momentos reservados.",
        "Alto": "Mayor orientación a la interacción, sociabilidad y energía grupal.",
    },
    "conscientiousness": {
        "Bajo": "Puede requerir mayor estructura y apoyo en organización y seguimiento.",
        "Medio": "Organización y cumplimiento adecuados, con variación posible.",
        "Alto": "Fuerte orientación a la organización, planificación y cumplimiento.",
    },
    "openness": {
        "Bajo": "Preferencia orientativa por lo conocido y procedimientos establecidos.",
        "Medio": "Apertura variable según la familiaridad del contexto.",
        "Alto": "Fuerte interés por ideas nuevas, creatividad y experiencias diversas.",
    },
    "agreeableness": {
        "Bajo": "Mayor orientación a sostener posiciones propias y confrontar desacuerdos.",
        "Medio": "Equilibrio orientativo entre cooperación y defensa de intereses.",
        "Alto": "Fuerte tendencia a cooperar, confiar y considerar a los demás.",
    },
}
# Ítems originales, por si una pregunta llega sin rasgo
ITEMS = {
    "mini-1": "neuroticism", "mini-2": "extraversion", "mini-3": "conscientiousness", "mini-4": "openness",
    "mini-5": "agreeableness", "mini-6": "neuroticism", "mini-7": "extraversion", "mini-8": "conscientiousness",
    "mini-9": "openness", "mini-10": "agreeableness", "mini-11": "neuroticism", "mini-12": "extraversion",
    "mini-13": "conscientiousness", "mini-14": "openness", "mini-15": "agreeableness", "mini-16": "neuroticism",
    "mini-17": "extraversion", "mini-18": "conscientiousness", "mini-19": "openness", "mini-20": "agreeableness",
}


def nivel(puntaje: int) -> str:
    # 4-8 Bajo | 9-14 Medio | 15-20 Alto
    if puntaje <= 8:
        return "Bajo"
    if puntaje <= 14:
        return "Medio"
    return "Alto"


def calificar_mini_ipip(preguntas, respuestas: dict) -> dict:
    """Suma cada rasgo (4 a 20) y el total sobre 100."""
    calificadas, sumas, maximos = [], dict.fromkeys(RASGOS, 0), dict.fromkeys(RASGOS, 0)
    for p in preguntas:
        r = respuestas.get(p.id)
        valor = r.likertValue if r and r.likertValue is not None else None
        if valor is None and r and r.selectedOptionIndexes:
            valor = r.selectedOptionIndexes[0] + 1
        valor = valor if isinstance(valor, int) and 1 <= valor <= 5 else 0
        rasgo = p.trait if p.trait in RASGOS else ITEMS.get(p.id)
        if rasgo:
            sumas[rasgo] += valor
            maximos[rasgo] += 5
        calificadas.append({"pregunta": p, "puntos": valor, "elegidos": [valor - 1] if valor else [], "likert": valor or None})

    rasgos = []
    for rasgo in RASGOS:
        if not maximos[rasgo]:
            continue
        banda = nivel(sumas[rasgo])
        rasgos.append({"trait": rasgo, "label": ETIQUETAS[rasgo], "score": sumas[rasgo], "maxScore": maximos[rasgo],
                       "band": banda, "interpretation": INTERPRETACIONES[rasgo][banda]})
    return {"total": sum(c["puntos"] for c in calificadas), "maximo": 5 * len(preguntas),
            "calificadas": calificadas, "rasgos": rasgos, "perfil": None}


# ---------- Juicio Situacional ----------

# Claves de referencia de ES1 a ES5 (opción -> puntos)
CLAVES = {
    "1": ({1: 2}, {0: 2, 3: 1, 2: 1}),
    "2": ({0: 2, 1: 1}, {3: 2, 2: 1}),
    "3": ({1: 2, 0: 1}, {2: 2, 3: 1}),
    "4": ({0: 2, 3: 1}, {2: 2, 1: 1}),
    "5": ({0: 2, 1: 1}, {3: 2, 2: 1}),
}
PERFILES = [
    (15, "Alto criterio situacional"),
    (9, "Criterio intermedio / mixto"),
    (0, "Riesgo / baja alineación"),
]


def clave_de(pregunta, opciones) -> tuple[dict, dict]:
    """Clave del escenario: la editada por el admin o, si no tiene, la de referencia."""
    mejor = {i: o.best_points for i, o in enumerate(opciones) if o.best_points}
    peor = {i: o.worst_points for i, o in enumerate(opciones) if o.worst_points}
    escenario = re.search(r"\bES([1-5])\b", f"{pregunta.id} {pregunta.text}", re.IGNORECASE)
    if escenario:
        ref_mejor, ref_peor = CLAVES[escenario.group(1)]
        return mejor or ref_mejor, peor or ref_peor
    return mejor, peor


def perfil(total: int) -> str:
    return next(etiqueta for minimo, etiqueta in PERFILES if total >= minimo)


def calificar_juicio(preguntas, opciones: dict, respuestas: dict, automatico: bool) -> dict:
    """+2, +1 o 0 por MEJOR y por PEOR en cada escenario (máx. 4 por escenario, 20 en total)."""
    calificadas = []
    for p in preguntas:
        ops = opciones.get(p.id, [])
        r = respuestas.get(p.id)
        mejor = r.bestOptionIndex if r else None
        peor = r.worstOptionIndex if r else None
        if (mejor is None or peor is None) and r and r.selectedOptionIndexes and len(r.selectedOptionIndexes) == 2:
            mejor, peor = r.selectedOptionIndexes
        mejor = mejor if isinstance(mejor, int) and 0 <= mejor < len(ops) else None
        peor = peor if isinstance(peor, int) and 0 <= peor < len(ops) else None
        if mejor is not None and mejor == peor:
            if not automatico:
                raise HTTPException(400, "En cada escenario la opción MEJOR y la PEOR deben ser distintas.")
            mejor = peor = None
        if not automatico and (mejor is None or peor is None):
            raise HTTPException(400, "Elige una opción MEJOR y una PEOR en todos los escenarios.")

        clave_mejor, clave_peor = clave_de(p, ops)
        puntos = (clave_mejor.get(mejor, 0) if mejor is not None else 0) + (clave_peor.get(peor, 0) if peor is not None else 0)
        elegidos = [mejor, peor] if mejor is not None and peor is not None else []
        calificadas.append({"pregunta": p, "puntos": puntos, "elegidos": elegidos, "mejor": mejor, "peor": peor})

    total = sum(c["puntos"] for c in calificadas)
    return {"total": total, "maximo": 4 * len(preguntas), "calificadas": calificadas, "rasgos": [], "perfil": perfil(total)}
