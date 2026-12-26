"""Contexto compartido: lo mismo para TODOS los modelos, locales o en la nube.

Cada respuesta puede salir de un modelo distinto (chat, código, visión, documentos, Claude…).
Este módulo arma lo que todos necesitan para seguir la conversación:
  1. los últimos mensajes, 2. un resumen de lo anterior, 3. los archivos del chat que vienen al caso
  y 4. los datos que el usuario pidió recordar.
"""
import re
from dataclasses import dataclass, field

from core import documents
from core.tasks import CODE_EXTENSIONS

LOCAL_HISTORY = 9000      # caracteres de conversación reciente (~3k tokens: fluido en CPU)
CLOUD_HISTORY = 60000
SUMMARIZE_AFTER = 7000    # a partir de aquí conviene resumir lo viejo

_FOLLOW_START = re.compile(
    r"^\W*(y|entonces|pero|ahora|tambi[eé]n|adem[aá]s|otra vez|de nuevo|m[aá]s|menos|sigue|contin[uú]a|"
    r"por qu[eé]|c[oó]mo as[ií]|s[ií]|sip|no|ok|dale|va)\b", re.I)
_FOLLOW_WORDS = re.compile(
    r"\blo\s+(?!que\b|mejor\b|peor\b|m[aá]s\b|siguiente\b)\w+|\b(eso|esto|ese|esa|esos|esas|aqu[ií]|ah[ií]|anterior|mismo|misma|"
    r"hazlo|ponlo|dilo|explicalo|resumelo|agregale|cambiale|quitale|mejoralo|corrigelo|traducelo|ampliala|"
    r"\w*[áéíóú]\w*(lo|la|los|las|le|les|melo|mela))\b", re.I)

_VISUAL = re.compile(r"\b(imagen|im[aá]genes|fotos?|fotograf[ií]a|captura|pantallazo|dibujo|esquem[aá]tico|"
                     r"diagrama|plano|video|v[ií]deo|fotograma)\b|\bqu[eé] (ves|se ve|aparece)\b|\bves\b", re.I)
_VISUAL_DETAIL = re.compile(
    r"de qu[eé] color|cu[aá]nt[oa]s? (hay|son|ves|aparecen|se ven)|qu[eé] (hay|dice|pone|marca|lleva|trae)\b|"
    r"(d[oó]nde est[aá]|qui[eé]n(es)? (es|son|aparecen?))\W*$|descr[ií]be|transcr[ií]be|\bse (ve|nota|aprecia)", re.I)
_DOC = re.compile(r"\b(documento|archivo|pdf|p[aá]gina|cap[ií]tulo|secci[oó]n|manual|informe|contrato|datasheet|"
                  r"texto|c[oó]digo|script|res[uú]m\w*|seg[uú]n)\b", re.I)
_CREATE = re.compile(r"\b(genera|gen[eé]rame|crea|cr[eé]ame|dibuja|dib[uú]jame|haz|hazme|pinta|escribe|escr[ií]beme|"
                     r"busca|b[uú]scame|descarga)\b", re.I)


def is_followup(text: str) -> bool:
    """¿El mensaje depende de lo anterior? («ahora agrégale…», «¿y eso?», «sip»)"""
    text = (text or "").strip()
    return bool(text) and len(text) < 160 and bool(_FOLLOW_START.search(text) or _FOLLOW_WORDS.search(text))


def _is_visual(att) -> bool:
    return att["kind"] in ("image", "video")


def pick_files(text: str, new: list, shelf: list, last_used_ids=(), recent_ids=()) -> list:
    """Archivos que necesita este mensaje. shelf: todos los del chat, del más viejo al más nuevo.
    last_used_ids: los del turno anterior; recent_ids: los últimos que se usaron hace pocos turnos.
    Los que no se acaban de adjuntar llevan reused=True."""
    if new:
        return list(new)
    if not shelf or not (text or "").strip():
        return []
    low = text.lower()

    def reuse(items):
        return [dict(a, reused=True) for a in items]

    named = [a for a in shelf if a["filename"].lower() in low
             or (len(a["filename"].rsplit(".", 1)[0]) > 3 and a["filename"].rsplit(".", 1)[0].lower() in low)]
    if named:
        return reuse(named[-3:])

    creating = bool(_CREATE.search(text))
    visuals = [a for a in shelf if _is_visual(a)]
    docs = [a for a in shelf if not _is_visual(a)]
    recent = [a for a in shelf if a.get("id") in set(last_used_ids)]
    if not creating or is_followup(text):
        recent_docs = [a for a in recent if not _is_visual(a)]
        if visuals and _VISUAL.search(text):
            return reuse([a for a in recent if _is_visual(a)] or visuals[-1:])
        if docs and _DOC.search(text):
            return reuse(recent_docs or docs[-1:])
    if creating:
        return []
    # El turno anterior usó un archivo y esta pregunta sigue sobre él
    if recent and is_followup(text):
        return reuse(recent)
    # O se usó hace poco y la pregunta es claramente sobre él
    near = recent or [a for a in shelf if a.get("id") in set(recent_ids)]
    return reuse([a for a in near if (_VISUAL_DETAIL.search(text) if _is_visual(a) else _related(text, a))])


def _related(question: str, att: dict) -> bool:
    terms = set(documents._terms(question))
    if len(terms) < 2:
        return False
    words = set(documents._terms(att.get("content", "")[:400000]))
    return len(terms & words) / len(terms) >= 0.6


# ---------- conversación ----------
@dataclass
class Context:
    history: list = field(default_factory=list)   # [{"role","content"}] listo para cualquier modelo
    summary: str = ""
    facts: list = field(default_factory=list)
    last_role: str = ""
    last_files: list = field(default_factory=list)
    recent_files: list = field(default_factory=list)

    @property
    def last_user_text(self) -> str:
        return next((m["content"] for m in reversed(self.history) if m["role"] == "user"), "")

    def system_block(self) -> str:
        """Se agrega al prompt de sistema de cualquier modelo."""
        parts = []
        if self.facts:
            parts.append("Datos que el usuario te pidió recordar:\n" + "\n".join(f"- {f}" for f in self.facts))
        if self.summary:
            parts.append("Resumen de lo que ya hablaron antes en esta conversación:\n" + self.summary)
        return ("\n\n" + "\n\n".join(parts)) if parts else ""


def pairs(messages: list) -> list:
    """Turnos completos (pregunta + respuesta confiable). Los errores y las respuestas
    desmentidas por la app se ven en pantalla, pero ningún modelo las lee."""
    out, pending = [], None
    for m in messages:
        if m["role"] == "user":
            pending = m
        elif pending is not None:
            if m["meta"].get("trusted", True) and not m["meta"].get("error"):
                out.append((pending, m))
            pending = None
    return out


def _user_text(m: dict) -> str:
    files = m["meta"].get("files") or []
    mark = f"[Adjuntó: {', '.join(files)}] " if files else ""
    return mark + m["content"]


def _trim(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = int(limit * 0.7)
    return text[:head] + "\n[…]\n" + text[-(limit - head):]


def build(messages: list, chat: dict, facts: list, local: bool) -> Context:
    budget = LOCAL_HISTORY if local else CLOUD_HISTORY
    turns = pairs(messages)
    ctx = Context(facts=[f["text"] if isinstance(f, dict) else f for f in facts][-40:])
    if not turns:
        return ctx
    ctx.last_role = turns[-1][1]["meta"].get("role", "")
    used_by_turn = [u["meta"].get("used_ids") or [] for u, _ in turns[-3:]]
    ctx.last_files = used_by_turn[-1]
    ctx.recent_files = next((ids for ids in reversed(used_by_turn) if ids), [])

    kept, used = [], 0
    for i, (u, a) in enumerate(reversed(turns)):
        # El último turno va casi completo («ahora agrégale comentarios» necesita el código entero)
        limit = budget if i == 0 else budget // 3
        ut, at = _trim(_user_text(u), min(limit, 2500)), _trim(a["content"], int(limit * 0.8))
        if kept and used + len(ut) + len(at) > budget:
            break
        used += len(ut) + len(at)
        kept.append((ut, at))
    dropped = turns[: len(turns) - len(kept)]
    for ut, at in reversed(kept):
        ctx.history += [{"role": "user", "content": ut}, {"role": "assistant", "content": at}]

    if dropped:
        upto = (chat or {}).get("summary_upto") or 0
        ctx.summary = (chat or {}).get("summary") or ""
        # Lo que el resumen todavía no cubre se apunta en corto, para no perder el hilo
        loose = [f"- Usuario: {' '.join(_user_text(u).split())[:140]} → JARVIS: {' '.join(a['content'].split())[:160]}"
                 for u, a in dropped if a["id"] > upto][-8:]
        ctx.summary = "\n".join(p for p in [ctx.summary, *loose] if p)
    return ctx


def pending_summary(messages: list, chat: dict):
    """(texto_a_resumir, último_id) si ya hay suficiente conversación vieja sin resumir; si no, None."""
    turns = pairs(messages)
    upto = (chat or {}).get("summary_upto") or 0
    total, cut = 0, 0
    for i, (u, a) in enumerate(reversed(turns)):
        total += len(u["content"]) + len(a["content"])
        if total > SUMMARIZE_AFTER and i >= 1:
            cut = len(turns) - i
            break
    old = [(u, a) for u, a in turns[:cut] if a["id"] > upto]
    if len(old) < 2:
        return None
    text = "\n".join(f"Usuario: {_trim(_user_text(u), 700)}\nJARVIS: {_trim(a['content'], 900)}" for u, a in old)
    return _trim(text, 9000), old[-1][1]["id"]


SUMMARY_PROMPT = (
    "Resume esta conversación en español en un máximo de 10 viñetas cortas. Conserva nombres, cifras, decisiones, "
    "archivos y lo que quedó pendiente. No agregues nada que no esté en el texto.\n\n"
)


def is_code_file(att: dict) -> bool:
    return att.get("filename", "").lower().endswith(CODE_EXTENSIONS)
