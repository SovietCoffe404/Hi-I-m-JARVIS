import os
import base64

TEXT_EXTENSIONS = {
    ".txt", ".py", ".js", ".ts", ".json", ".md", ".csv", ".log", ".yaml", ".yml", ".toml",
    ".html", ".css", ".java", ".kt", ".c", ".cpp", ".h", ".hpp", ".ino", ".xml", ".ini", ".cfg",
    ".rs", ".go", ".cs", ".sh", ".ps1", ".bat", ".sql", ".kicad_sch", ".kicad_pcb", ".net", ".srt",
}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
DOCX_EXTENSIONS = {".docx"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
PDF_EXTENSIONS = {".pdf"}
STEP_EXTENSIONS = {".step", ".stp"}


def detect_file_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in PDF_EXTENSIONS:
        return "pdf"
    if ext in STEP_EXTENSIONS:
        return "step"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in DOCX_EXTENSIONS:
        return "docx"
    if ext in TEXT_EXTENSIONS:
        return "text"
    return "unknown"


def read_text(path: str, max_chars: int) -> dict:
    size = os.path.getsize(path)
    parts = []
    read_so_far = 0
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        while read_so_far < max_chars:
            chunk = f.read(min(65536, max_chars - read_so_far))
            if not chunk:
                break
            parts.append(chunk)
            read_so_far += len(chunk)
    content = "".join(parts)
    return {"content": content, "truncated": size > max_chars, "size_bytes": size}


def read_pdf(path: str, max_pages: int = 300) -> dict:
    from pypdf import PdfReader
    reader = PdfReader(path)
    total_pages = len(reader.pages)
    pages_to_read = min(total_pages, max_pages)
    parts = []
    for i in range(pages_to_read):
        try:
            parts.append(reader.pages[i].extract_text() or "")
        except Exception:
            continue
    return {"content": "\n\n".join(parts), "truncated": total_pages > max_pages, "total_pages": total_pages}


def read_image_as_base64(path: str) -> dict:
    with open(path, "rb") as f:
        data = f.read()
    encoded = base64.b64encode(data).decode("utf-8")
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = "jpeg" if ext == "jpg" else ext
    return {"base64": encoded, "mime": f"image/{mime}", "size_bytes": len(data)}


def read_step_header(path: str, max_chars: int = 4000) -> dict:
    """Solo lee la sección de encabezado/metadatos de un STEP, no la geometría 3D completa
    (eso necesitaría una librería CAD aparte como pythonOCC o FreeCAD)."""
    header_lines = []
    inside_header = False
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if "HEADER" in line.upper():
                inside_header = True
            if inside_header:
                header_lines.append(line)
            if "ENDSEC" in line.upper() and inside_header:
                break
            if sum(len(l) for l in header_lines) > max_chars:
                break
    content = "".join(header_lines) or "(No se encontró sección de encabezado legible)"
    size = os.path.getsize(path)
    note = (
        "Nota: solo se leyó el encabezado/metadatos del archivo STEP, no la geometría 3D "
        "completa (dimensiones, volumen, etc.) — eso requeriría una librería CAD aparte."
    )
    return {"content": content, "size_bytes": size, "note": note}


def read_docx(path: str) -> dict:
    """Texto de un Word (.docx) sin librerías extra: es un zip con XML."""
    import re
    import zipfile
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    import html
    return {"content": html.unescape(text).strip()}
