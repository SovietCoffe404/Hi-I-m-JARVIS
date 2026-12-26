"""La app verifica lo que el modelo dice, en vez de confiar en él.

- Registra qué herramientas se ejecutaron DE VERDAD en cada turno.
- Detecta cuando el modelo afirma haber hecho algo (crear un archivo, abrir una app…) sin hacerlo.
- Arma las notas que se muestran bajo cada respuesta: acciones reales, fuentes y si la
  respuesta salió de internet o del entrenamiento del modelo.
"""
import re

from core.engine.errors import Cancelled

# ---------- registro de acciones reales ----------


class RecordingExecutor:
    """Envuelve al ToolExecutor y anota cada llamada real con su resultado."""

    def __init__(self, inner, on_action=None, should_stop=lambda: False):
        self.inner = inner
        self.on_action = on_action
        self.should_stop = should_stop
        self.calls = []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def execute(self, name, args):
        if self.should_stop():
            raise Cancelled()      # «Detener» también frena las acciones pendientes
        if self.on_action:
            self.on_action(PROGRESS.get(name, "Trabajando…"))
        result = self.inner.execute(name, args or {})
        if not isinstance(result, dict):
            result = {"status": "ok", "result": result}
        self.calls.append({"name": name, "args": args or {}, "result": result,
                           "status": result.get("status", "ok")})
        return result

    def succeeded(self, names) -> bool:
        return any(c["name"] in names and c["status"] == "ok" for c in self.calls)


# ---------- afirmaciones sin respaldo ----------
_SENT_SPLIT = re.compile(r"(?<=[.!?\n])\s+")
# Si antes de la afirmación aparece algo así, es una oferta o un condicional, no una afirmación
_HYPOTHETICAL = re.compile(
    r"(\b(quieres|deseas|puedo|podr[ií]a|podemos|necesito|necesitas|si|cuando|una vez|para que|"
    r"te gustar[ií]a|antes de|no)\b|¿)",
    re.I,
)

CLAIMS = [
    ("crear o modificar un archivo", {"write_file", "edit_file", "run_shell_command"},
     r"\b(he|ha sido|han sido|fue|se ha|se han|ya est[aá]n?|qued[oó])\s+(\w+\s+){0,2}"
     r"(cread|guardad|escrit|editad|modificad|actualizad)[oa]s?\b|"
     r"\barchivos?\b[^.\n]{0,60}?\b(cread|guardad|escrit|editad|modificad)[oa]s?\b|"
     r"\b(cre[eé]|guard[eé]|escrib[ií]|edit[eé]|modifiqu[eé])\s+(el|los|un|tu|tus|la|en)\b"),
    ("generar una imagen", {"generate_image"},
     r"\b(he|ya|fue|ha sido)\s+(\w+\s+){0,2}generad[oa]\b|\bimagen\b[^.\n]{0,40}?\b(generad|cread)a\b|"
     r"\bgener[eé]\s+(la|una|tu)\s+imagen"),
    ("programar un recordatorio", {"set_reminder"},
     r"\brecordatorio\b[^.\n]{0,40}?\b(programad|cread|configurad|agendad)o\b|"
     r"\b(he|ya)\s+(programad|agendad|configurad)o\b|\bprogram[eé]\s+(el|un|tu)\s+recordatorio"),
    ("abrir una aplicación", {"launch_app"},
     r"\b(he|ya|ha sido|fue)\s+(\w+\s+){0,1}abiert[oa]\b|\babr[ií]\s+(el|la|tu)\b"),
    ("controlar un dispositivo de la casa", {"smart_home_control"},
     r"\b(he|ya|ha sido|fue)\s+(encendid|apagad|prendid)[oa]\b|\b(encend[ií]|apagu[eé]|prend[ií])\s+(el|la|las|los)\b|"
     r"\b(luz|luces|foco|l[aá]mpara)\b[^.\n]{0,30}?\b(encendid|apagad|prendid)[oa]s?\b"),
    ("ejecutar un comando", {"run_shell_command"},
     r"\b(he|ya|ha sido|fue)\s+ejecutad[oa]\b|\bejecut[eé]\s+(el|un|tu)\s+(comando|script)|"
     r"\bcomando\b[^.\n]{0,40}?\bejecutado\b"),
    ("registrar un proyecto", {"create_project", "update_project_status"},
     r"\bproyecto\b[^.\n]{0,40}?\b(cread|registrad|actualizad|guardad)o\b|"
     r"\b(registr[eé]|cre[eé]|actualic[eé])\s+(el|tu)\s+proyecto"),
    ("copiar al portapapeles", {"set_clipboard"},
     r"\bcopiad[oa]\s+al\s+portapapeles|\b(he|ya)\s+copiad[oa]\b|\bcopi[eé]\s+(el|al|tu)\b"),
    ("guardar un dato en la memoria", {"remember_fact"},
     r"\b(he|ya)\s+(guardad|anotad|memorizad)o\b|\b(guard[eé]|anot[eé])\s+(ese|el|este|tu)\s+dato|"
     r"\b(lo|la) recordar[eé]\b"),
    ("borrar un dato de la memoria", {"forget_fact"},
     r"\b(he|ya)\s+(lo\s+)?(olvidad|borrad)o\b.{0,30}\b(dato|memoria)\b|\bborr[eé]\s+(ese|el|este)\s+dato"),
]
_CLAIMS = [(label, tools, re.compile(pattern, re.I)) for label, tools, pattern in CLAIMS]


def unbacked_claims(reply: str, recorder: RecordingExecutor) -> list:
    """Acciones que el modelo dice haber hecho pero que no se ejecutaron con éxito."""
    found = []
    for sentence in _SENT_SPLIT.split(reply or ""):
        for label, tools, pattern in _CLAIMS:
            if label in found:
                continue
            match = pattern.search(sentence)
            if not match or _HYPOTHETICAL.search(sentence[:match.start()]):
                continue
            if not recorder.succeeded(tools):
                found.append(label)
    return found


def retry_message(original: str, claims: list) -> str:
    return (
        f"{original}\n\n[AVISO DE LA APP: en tu respuesta anterior dijiste que lograste "
        f"{', '.join(claims)}, pero NO llamaste a ninguna herramienta, así que no ocurrió nada. "
        "Si el usuario lo pidió, llama ahora a la herramienta correspondiente con sus argumentos. "
        "Si no puedes, dilo con honestidad. Nunca digas que hiciste algo que no hiciste.]"
    )


def flagged_reply(reply: str, claims: list) -> str:
    return (
        f"⚠ Ojo: no se ejecutó ninguna acción para {', '.join(claims)}. "
        "El modelo dijo que sí, pero no es cierto. Prueba pedirlo de otra forma o usa un modelo más capaz.\n\n"
        + reply
    )


# ---------- notas bajo la respuesta ----------
PROGRESS = {
    "web_search": "Buscando en internet…", "fetch_page": "Leyendo la página…",
    "generate_image": "Creando la imagen…", "write_file": "Preparando el archivo…",
    "edit_file": "Editando el archivo…", "read_file": "Leyendo el archivo…",
    "run_shell_command": "Preparando el comando…", "list_directory": "Mirando la carpeta…",
    "launch_app": "Abriendo la aplicación…",
}

ACTION_LABELS = {
    "launch_app": "Abrir app", "list_installed_apps": "Listar apps", "set_reminder": "Recordatorio",
    "smart_home_control": "Casa", "list_smart_home_devices": "Dispositivos",
    "run_shell_command": "Comando", "write_file": "Archivo escrito", "edit_file": "Archivo editado",
    "read_file": "Archivo leído", "list_directory": "Carpeta listada", "generate_image": "Imagen",
    "create_project": "Proyecto creado", "list_projects": "Proyectos",
    "update_project_status": "Proyecto actualizado", "list_recent_actions": "Historial de acciones",
    "remember_fact": "Recordado", "forget_fact": "Olvidado", "web_search": "Búsqueda web",
    "fetch_page": "Página leída", "get_system_status": "Estado del sistema",
    "read_clipboard": "Portapapeles leído", "set_clipboard": "Portapapeles",
}
_DETAIL_KEYS = ("path", "command", "query", "url", "app_name", "entity", "name", "when", "prompt", "text")

_SMALLTALK = re.compile(
    r"^\s*(hola|hey|buen[oa]s|gracias|ok|okay|vale|sip|s[ií]|no|adi[oó]s|qu[eé] tal|"
    r"c[oó]mo est[aá]s|perfecto|genial|jaja)\b", re.I)


def _detail(call) -> str:
    result = call["result"]
    value = result.get("path") if call["name"] in ("write_file", "generate_image") else None
    if not value:
        for key in _DETAIL_KEYS:
            if call["args"].get(key):
                value = str(call["args"][key])
                break
    if not value:
        return ""
    value = value.replace("\n", " ")
    return " → " + (value[:70] + "…" if len(value) > 70 else value)


def action_notes(recorder: RecordingExecutor) -> list:
    notes = []
    for call in recorder.calls:
        label = ACTION_LABELS.get(call["name"], call["name"])
        status = call["status"]
        if status == "ok":
            notes.append(f"✅ {label}{_detail(call)}")
        elif status == "cancelled":
            notes.append(f"✋ {label}: cancelado por ti")
        else:
            msg = str(call["result"].get("message", ""))[:90]
            notes.append(f"⚠ {label} falló: {msg}")
    return notes


def web_urls(recorder: RecordingExecutor) -> list:
    urls = []
    for call in recorder.calls:
        if call["status"] != "ok":
            continue
        if call["name"] == "fetch_page":
            urls.append(call["result"].get("url") or call["args"].get("url", ""))
        elif call["name"] == "web_search":
            urls.extend(r.get("url", "") for r in call["result"].get("results", [])[:3])
    return [u for u in urls if u]


def created_files(recorder: RecordingExecutor) -> tuple:
    """(imágenes generadas, archivos escritos) que existen de verdad en este turno."""
    images, paths = [], []
    for call in recorder.calls:
        path = call["result"].get("path")
        if call["status"] != "ok" or not path:
            continue
        if call["name"] == "generate_image":
            images.append(path)
        elif call["name"] in ("write_file", "edit_file") and path not in paths:
            paths.append(path)
    return images, paths


def source_notes(user_text: str, recorder: RecordingExecutor, auto_urls: list, web_status: str,
                 files: list = None, label_sources: bool = True, has_history: bool = False) -> list:
    """De dónde salió la respuesta. Lo decide la app con lo que realmente pasó."""
    notes = []
    urls = list(dict.fromkeys((auto_urls or []) + web_urls(recorder)))
    if urls:
        notes.append("🌐 Con información de internet")
        notes.extend(f"   {u}" for u in urls[:4])
    elif web_status == "disabled":
        notes.append("🔌 La búsqueda web está apagada: no consulté internet")
    elif web_status.startswith("failed"):
        notes.append(f"⚠ No pude consultar internet: {web_status.split(':', 1)[1].strip()}")
    if files:
        notes.append(f"📎 Basado en {', '.join(f['filename'] for f in files)}")
    if notes and (urls or files):
        return notes

    acted = any(c["status"] == "ok" for c in recorder.calls)
    if label_sources and not acted and not _SMALLTALK.match(user_text or ""):
        base = "mi entrenamiento y este chat" if has_history else "mi entrenamiento"
        notes.append(f"📚 De {base}, no de internet: puede estar desactualizado")
    return notes
