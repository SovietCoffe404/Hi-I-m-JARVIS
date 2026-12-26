import re
from core.tool_definitions import TOOLS

# Un modelo de 7B rinde mucho mejor con 3-6 herramientas a la vista que con 21,
# y además responde más rápido en CPU (menos texto que procesar en cada mensaje).

TOOL_GROUPS = {
    "web": ["web_search", "fetch_page"],
    "system": ["get_system_status", "read_clipboard", "set_clipboard"],
    "files": ["read_file", "list_directory", "write_file", "edit_file", "run_shell_command"],
    "apps": ["launch_app", "list_installed_apps", "set_reminder"],
    "home": ["smart_home_control", "list_smart_home_devices"],
    "image": ["generate_image"],
    "projects": ["create_project", "list_projects", "update_project_status"],
    "meta": ["list_recent_actions"],
    "memory": ["remember_fact", "forget_fact"],
}

GROUP_PATTERNS = {
    "web": r"busca|b[uú]squeda|internet|\bweb\b|https?://|www\.|noticia|[uú]ltim[oa]|reciente|precio|clima|versi[oó]n|p[aá]gina|sitio",
    "system": r"\bram\b|\bcpu\b|disco|almacenamiento|bater[ií]a|rendimiento|portapapeles|copi[eé]|copia (al|el|este|esto)",
    "files": r"archivo|carpeta|directorio|escritorio|descargas|documentos|\.py\b|\.txt\b|\.json\b|comando|ejecuta|terminal|powershell|crea (un|el|una)|escribe (un|el)|edita|\blee\b|\bleer\b|contenido de",
    "apps": r"abre|abrir|inicia|lanza|aplicaci[oó]n|programa|recu[eé]rdame|recordatorio|alarma|bloc de notas|calculadora|chrome",
    "home": r"\bluz\b|luces|enciende|apaga|prende|foco|l[aá]mpara|casa inteligente|dispositivo|home assistant",
    "image": r"imagen|dibuja|ilustra|genera una|foto de|pinta|logo",
    "projects": r"proyecto",
    "meta": r"acciones|auditor|historial|qu[eé] hiciste",
    # Solo cuando el usuario lo pide: una página web nunca puede meter datos en la memoria por su cuenta
    "memory": r"\brecuerda\b|recuerda que|acu[eé]rdate|memoriza|no olvides que|ten en cuenta que|\bolvida\b|olv[ií]date",
}

ALL_NAMES = [t["function"]["name"] for t in TOOLS]
_COMPILED = {group: re.compile(pattern, re.I) for group, pattern in GROUP_PATTERNS.items()}


def select_tools(message: str, history=None, web_enabled: bool = True, followup: bool = False) -> list:
    """Herramientas relevantes para este mensaje. La web siempre está disponible
    (para que el modelo pueda buscar en vez de adivinar)."""
    user_text = message[:400]
    context = user_text

    # Respuestas cortas como "sí" o "sip" heredan el tema del mensaje anterior del usuario
    if (followup or len(user_text.strip()) < 20) and history:
        previous = [
            m["content"] for m in history
            if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str)
        ][-2:]
        context = " ".join(previous) + " " + user_text

    wanted = {"web"} if web_enabled else set()
    for group, pattern in _COMPILED.items():
        if group == "web" and not web_enabled:
            continue
        if group == "memory" and not pattern.search(user_text):
            continue
        if pattern.search(context):
            wanted.add(group)

    names = set()
    for group in wanted:
        names.update(TOOL_GROUPS[group])
    return [tool for tool in TOOLS if tool["function"]["name"] in names]
