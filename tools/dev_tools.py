import os
import subprocess

from core.app_paths import user_folders
from core.system_info import IS_WINDOWS

READ_LIMIT = 6000
_ALIASES = {
    "escritorio": "desktop", "desktop": "desktop",
    "documentos": "documents", "documents": "documents", "mis documentos": "documents",
    "descargas": "downloads", "downloads": "downloads",
    "imagenes": "pictures", "imágenes": "pictures", "pictures": "pictures",
}


def resolve_path(path: str) -> str:
    """Convierte rutas como 'escritorio/notas.txt', '~/x' o 'notas.txt' en rutas completas reales.
    Una ruta relativa sin carpeta conocida va a Documentos\\JARVIS."""
    raw = os.path.expandvars(os.path.expanduser((path or "").strip().strip('"').strip("'")))
    if os.path.isabs(raw):
        return os.path.normpath(raw)
    folders = user_folders()
    parts = raw.replace("\\", "/").split("/")
    first = parts[0].lower()
    if first in _ALIASES:
        return os.path.normpath(os.path.join(folders[_ALIASES[first]], *parts[1:]))
    return os.path.normpath(os.path.join(folders["documents"], "JARVIS", raw))


class DevTools:
    def run_shell_command(self, command: str) -> dict:
        try:
            shell = ["powershell", "-NoProfile", "-Command"] if IS_WINDOWS else ["bash", "-c"]
            result = subprocess.run([*shell, command], stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, timeout=60)
            output = (result.stdout or "") + (("\n" + result.stderr) if result.stderr else "")
            status = "ok" if result.returncode == 0 else "error"
            return {"status": status, "exit_code": result.returncode, "output": output.strip()[:3000],
                    **({"message": (result.stderr or "")[:300]} if status == "error" else {})}
        except subprocess.TimeoutExpired:
            return {"status": "error", "message": "El comando tardó más de 60 s y se detuvo"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def write_file(self, path: str, content: str) -> dict:
        try:
            path = resolve_path(path)
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content or "")
            if not os.path.exists(path):
                return {"status": "error", "message": "El archivo no aparece después de escribirlo"}
            return {"status": "ok", "path": path, "bytes": os.path.getsize(path),
                    "message": f"Archivo guardado en {path}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def read_file(self, path: str) -> dict:
        try:
            path = resolve_path(path)
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(READ_LIMIT + 1)
            return {"status": "ok", "path": path, "content": content[:READ_LIMIT],
                    "truncated": len(content) > READ_LIMIT}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_directory(self, path: str) -> dict:
        try:
            path = resolve_path(path)
            entries = sorted(os.listdir(path))
            return {"status": "ok", "path": path, "entries": entries[:300], "total": len(entries)}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def edit_file(self, path: str, old_str: str, new_str: str) -> dict:
        try:
            path = resolve_path(path)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            count = content.count(old_str)
            if count == 0:
                return {"status": "error", "message": "El texto a buscar no está en el archivo"}
            if count > 1:
                return {"status": "error", "message": f"El texto aparece {count} veces: hazlo más específico"}
            with open(path, "w", encoding="utf-8") as f:
                f.write(content.replace(old_str, new_str))
            return {"status": "ok", "path": path, "message": f"Archivo editado: {path}"}
        except FileNotFoundError:
            return {"status": "error", "message": f"No existe el archivo: {path}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
