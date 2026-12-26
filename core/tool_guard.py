import json
import re

NUDGE = (
    "No escribas el nombre de la herramienta como texto ni anuncies que vas a usarla. "
    "Haz ahora la llamada real a la herramienta, con sus argumentos."
)

MAX_RESULT_CHARS = 6000

_ANNOUNCE = re.compile(
    r"ejecutando|voy a (usar|ejecutar|llamar)|uso la herramienta|usar[eé] la herramienta|llamar[eé] a",
    re.I,
)
_ASKS_ABOUT_TOOLS = re.compile(r"herramienta|qu[eé] puedes hacer|qu[eé] sabes hacer", re.I)


def looks_like_fake_tool_call(text: str, tool_names, user_message: str = "") -> bool:
    """True si el modelo escribió el nombre de una herramienta como texto
    (en un bloque de código, entre comillas, o anunciándola) en vez de llamarla de verdad."""
    if not text or _ASKS_ABOUT_TOOLS.search(user_message or ""):
        return False
    for name in tool_names:
        if not re.search(rf"\b{re.escape(name)}\b", text):
            continue
        if "```" in text or f"`{name}`" in text or _ANNOUNCE.search(text):
            return True
        if re.search(r"[\"']name[\"']\s*:\s*[\"']" + re.escape(name), text):
            return True
    return False


def clean_history(history, tool_names):
    """Quita del historial las respuestas donde el modelo 'fingió' usar una herramienta
    (y el mensaje del usuario que las provocó), para que no se las copie a sí mismo."""
    cleaned = []
    for message in history or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(message, dict) and message.get("role") == "assistant" and isinstance(content, str):
            previous_user = ""
            if cleaned and cleaned[-1].get("role") == "user" and isinstance(cleaned[-1].get("content"), str):
                previous_user = cleaned[-1]["content"]
            if looks_like_fake_tool_call(content, tool_names, previous_user):
                if cleaned and cleaned[-1].get("role") == "user":
                    cleaned.pop()
                continue
        cleaned.append(message)
    return cleaned


def format_tool_result(result) -> str:
    """Resultado de herramienta como JSON legible y con tamaño acotado."""
    try:
        text = json.dumps(result, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(result)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "… (recortado)"
    return text
