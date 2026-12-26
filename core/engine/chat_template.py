"""Convierte la conversación al formato exacto que espera cada modelo (su plantilla Jinja,
que viene dentro del archivo GGUF) y lee las llamadas a herramientas que devuelve."""
import json
import re
from datetime import datetime

from jinja2.sandbox import ImmutableSandboxedEnvironment

# Para modelos cuya plantilla no sabe de herramientas: formato Hermes/Qwen, el más extendido
FALLBACK_TOOLS_PROMPT = (
    "\n\n# Herramientas\n\nPuedes llamar funciones. Están descritas dentro de <tools></tools>:\n<tools>\n{tools}\n</tools>\n\n"
    "Para llamar una, responde SOLO con:\n<tool_call>\n{{\"name\": <nombre>, \"arguments\": <objeto JSON>}}\n</tool_call>"
)

STOP_STRINGS = ["<|im_end|>", "<|eot_id|>", "<|eom_id|>", "<|end|>", "<end_of_turn>", "<|endoftext|>"]


def _tojson(value, indent=None, ensure_ascii=False, **_):
    return json.dumps(value, ensure_ascii=ensure_ascii, indent=indent)


def _raise(message):
    raise ValueError(message)


_env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
_env.filters["tojson"] = _tojson
_env.globals["raise_exception"] = _raise
_env.globals["strftime_now"] = lambda fmt: datetime.now().strftime(fmt)


def supports_tools(template: str) -> bool:
    return bool(template) and "tools" in template


def _clean(messages):
    """Las plantillas concatenan texto: el contenido nunca puede ser None."""
    out = []
    for m in messages:
        m = dict(m)
        m["content"] = "" if m.get("content") is None else str(m["content"])
        if m.get("role") == "tool" and "name" not in m and m.get("tool_name"):
            m["name"] = m["tool_name"]
        out.append(m)
    return out


def render(template: str, messages, tools=None, bos_token: str = "", eos_token: str = "") -> str:
    messages = _clean(messages)
    tools = list(tools or [])
    if tools and not supports_tools(template):
        # Se describen las herramientas en el mensaje de sistema
        block = FALLBACK_TOOLS_PROMPT.format(tools="\n".join(_tojson(t) for t in tools))
        if messages and messages[0]["role"] == "system":
            messages[0]["content"] += block
        else:
            messages.insert(0, {"role": "system", "content": block.strip()})
        tools = []
    kwargs = dict(messages=messages, add_generation_prompt=True, bos_token=bos_token, eos_token=eos_token)
    if tools:
        kwargs["tools"] = tools
    return _env.from_string(template).render(**kwargs)


# ---------- lectura de llamadas a herramientas ----------
_TAGGED = re.compile(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", re.S)
_FENCED = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def _as_call(obj, tool_names):
    if not isinstance(obj, dict):
        return None
    name = obj.get("name") or (obj.get("function") or {}).get("name")
    if not name or (tool_names and name not in tool_names):
        return None
    args = obj.get("arguments", obj.get("parameters", (obj.get("function") or {}).get("arguments", {})))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    return {"name": name, "arguments": args if isinstance(args, dict) else {}}


def _loads(text):
    try:
        return json.loads(text)
    except ValueError:
        # A veces el modelo cierra con una llave de más o de menos
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                return None
    return None


def parse_tool_calls(text: str, tool_names):
    """Devuelve (texto_sin_llamadas, [llamadas]). Entiende <tool_call>, JSON suelto y bloques ```json."""
    text = (text or "").replace("<|python_tag|>", "").strip()
    calls = []
    for chunk in _TAGGED.findall(text):
        call = _as_call(_loads(chunk), tool_names)
        if call:
            calls.append(call)
    if calls:
        return _TAGGED.sub("", text).strip(), calls

    candidate = text
    fenced = _FENCED.fullmatch(text)
    if fenced:
        candidate = fenced.group(1)
    if candidate.startswith("{") and candidate.rstrip().endswith("}"):
        parsed = _loads(candidate)
        items = parsed if isinstance(parsed, list) else [parsed]
        calls = [c for c in (_as_call(i, tool_names) for i in items) if c]
        if calls:
            return "", calls
    # Varias líneas, cada una un JSON (estilo Llama 3.1)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines and all(l.startswith("{") and l.endswith("}") for l in lines):
        calls = [c for c in (_as_call(_loads(l), tool_names) for l in lines) if c]
        if calls and len(calls) == len(lines):
            return "", calls
    return text, []
