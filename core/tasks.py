import re

ROLE_LABELS = {
    "general": "chat",
    "code": "programación",
    "vision": "imágenes",
    "documents": "documentos",
}

_CODE = re.compile(
    r"c[oó]digo|script|funci[oó]n|programa(r|ci[oó]n)|\bbug\b|depura|compila|traceback|excepci[oó]n|"
    r"python|javascript|typescript|c\+\+|\bjava\b|kotlin|rust\b|arduino|esp32|stm32|firmware|micropython|"
    r"platformio|regex|\bsql\b|\bhtml\b|\bcss\b|\bapi\b|librer[ií]a|refactor|```",
    re.I,
)
CODE_EXTENSIONS = (".py", ".js", ".ts", ".c", ".cpp", ".h", ".hpp", ".ino", ".java", ".kt", ".rs",
                   ".cs", ".go", ".sh", ".ps1", ".html", ".css", ".sql")


def pick_role(text: str, files=None, previous_role: str = "") -> str:
    """Qué tipo de tarea es este mensaje (decide qué modelo local se usa).
    previous_role: tarea anterior si el mensaje la continúa («ahora agrégale comentarios» sigue siendo código)."""
    files = files or []
    if any(f["kind"] in ("image", "video") for f in files):
        return "vision"
    if files:
        code = all(f.get("filename", "").lower().endswith(CODE_EXTENSIONS) for f in files)
        return "code" if code else "documents"
    if _CODE.search(text or "") or previous_role == "code":
        return "code"
    return "general"
