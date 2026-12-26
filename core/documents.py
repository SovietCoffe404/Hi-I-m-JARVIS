"""Prepara documentos para el modelo sin pasarse de su memoria (contexto).

- Si el documento cabe, va completo.
- Si es grande y pides un resumen, se resume por partes con el modelo de documentos.
- Si es grande y haces una pregunta concreta, se mandan solo las partes que más se relacionan.
"""
import re
import unicodedata

LOCAL_BUDGET = 14000    # caracteres (~4k tokens): en CPU responde en menos de un minuto
CLOUD_BUDGET = 100000
CHUNK = 1500
SUMMARY_CHUNK = 8000
MAX_SUMMARY_CHUNKS = 12

_SUMMARY = re.compile(r"res[uú]m|de qu[eé] (trata|va|habla)|sinopsis|puntos (clave|principales)|en general|"
                      r"expl[ií]ca(me)? (el|este|todo)|analiza (el|este|todo)", re.I)
_STOP = set("""el la los las un una unos unas de del al a en y o u que se es son por para con sin sobre
como cual cuales donde cuando este esta estos estas ese esa eso lo le les mi tu su sus me te nos
hay muy mas pero tambien ya no si the and for with this that what which file archivo documento dice""".split())


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _terms(text: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]{3,}", _norm(text)) if w not in _STOP]


def _chunks(text: str, size: int) -> list:
    return [text[i:i + size] for i in range(0, len(text), size)]


def top_chunks(content: str, question: str, budget: int):
    chunks = _chunks(content, CHUNK)
    terms = set(_terms(question))
    if not terms:
        return chunks[: max(1, budget // CHUNK)], len(chunks)
    scored = []
    for i, chunk in enumerate(chunks):
        words = _terms(chunk)
        score = sum(1 for w in words if w in terms)
        scored.append((score, i))
    scored.sort(reverse=True)
    picked = sorted(i for score, i in scored[: max(1, budget // CHUNK)] if score > 0) or [0]
    return [chunks[i] for i in picked], len(chunks)


def extract(question: str, attachment: dict, budget: int, summarize=None):
    """Devuelve (bloque_de_texto, notas) con lo que cabe del archivo para responder la pregunta."""
    name = attachment.get("filename", "archivo")
    content = attachment.get("content", "")
    question = (question or "").strip()

    if not content.strip():
        return (f"[El archivo «{name}» no tiene texto legible. Si es un PDF escaneado, pide una captura o foto "
                "de la página para leerla con el modelo de visión.]"), [f"⚠ {name} no tiene texto que se pueda extraer"]

    if len(content) <= budget:
        body, notes = content, []
    elif (_SUMMARY.search(question) or not question) and summarize is not None:
        parts = _chunks(content, SUMMARY_CHUNK)
        notes = [f"📄 {name} es grande: lo resumí en {len(parts)} partes"]
        if len(parts) > MAX_SUMMARY_CHUNKS:
            step = len(parts) / MAX_SUMMARY_CHUNKS
            parts = [parts[int(i * step)] for i in range(MAX_SUMMARY_CHUNKS)]
            notes = [f"📄 {name} es muy grande: resumí {MAX_SUMMARY_CHUNKS} partes repartidas, no todo el texto"]
        body = "\n\n".join(f"[Parte {i + 1}] {summarize(p)}" for i, p in enumerate(parts))
    else:
        picked, total = top_chunks(content, question or name, budget)
        body = "\n\n[…]\n\n".join(picked)
        used = "la parte más relacionada" if len(picked) == 1 else f"las {len(picked)} partes más relacionadas"
        notes = [f"📄 {name} es grande: usé {used} con tu pregunta (de {total})"]

    extra = attachment.get("note", "")
    return (f"Contenido del archivo «{name}» (responde con base en él; si la respuesta no está aquí, dilo):\n"
            f"<<<\n{body}\n>>>" + (f"\n{extra}" if extra else "")), notes
