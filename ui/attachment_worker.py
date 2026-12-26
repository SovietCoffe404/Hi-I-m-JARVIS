import os

from PySide6.QtCore import QThread, Signal

from core.file_readers import (detect_file_type, read_docx, read_image_as_base64, read_pdf,
                               read_step_header, read_text)

MAX_TEXT_CHARS = 3_000_000
MAX_IMAGE_MB = 20


class AttachmentWorker(QThread):
    """Lee el archivo en segundo plano. El análisis (resumen, partes relevantes) se hace al enviar."""
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self):
        try:
            self.finished_ok.emit(self._read())
        except ImportError as e:
            self.failed.emit(f"Falta una librería para este archivo: {e.name}. Reinstala JARVIS.")
        except Exception as e:
            self.failed.emit(f"No pude leer el archivo: {e}")

    def _read(self) -> dict:
        kind = detect_file_type(self.path)
        name = os.path.basename(self.path)
        size_kb = os.path.getsize(self.path) // 1024

        if kind == "image":
            if size_kb > MAX_IMAGE_MB * 1024:
                raise ValueError(f"la imagen pesa más de {MAX_IMAGE_MB} MB")
            r = read_image_as_base64(self.path)
            if size_kb > 1500 or r["mime"] == "image/bmp":
                from core.engine.llm_engine import shrink_image
                r["base64"], r["mime"] = shrink_image(r["base64"], r["mime"], 1800)
            return {"filename": name, "kind": "image", "base64": r["base64"], "mime": r["mime"], "path": self.path,
                    "preview_text": f"{name} · {size_kb} KB"}

        if kind == "video":
            from core.video_reader import video_info   # requiere opencv-python
            info = video_info(self.path)
            return {"filename": name, "kind": "video", "path": self.path,
                    "preview_text": f"{name} · {info['seconds']:.0f} s"}

        note = ""
        if kind == "pdf":
            r = read_pdf(self.path)
            content = r["content"]
            detail = f"{r['total_pages']} páginas"
            if r.get("truncated"):
                note = "(Solo se leyeron las primeras 300 páginas.)"
        elif kind == "docx":
            content = read_docx(self.path)["content"]
            detail = f"{len(content) // 1000}k caracteres"
        elif kind == "step":
            r = read_step_header(self.path)
            content, note, detail = r["content"], r["note"], "encabezado STEP"
        elif kind == "text":
            r = read_text(self.path, max_chars=MAX_TEXT_CHARS)
            content = r["content"]
            detail = f"{len(content) // 1000}k caracteres"
            if r.get("truncated"):
                note = "(El archivo es muy grande: se leyó solo el inicio.)"
        else:
            raise ValueError(f"tipo de archivo no soportado todavía ({os.path.splitext(name)[1] or 'sin extensión'})")

        return {"filename": name, "kind": "text", "content": content, "note": note,
                "preview_text": f"{name} · {detail}"}
