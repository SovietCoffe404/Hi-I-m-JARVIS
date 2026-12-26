"""Descarga modelos GGUF de Hugging Face con progreso, reanudación y cancelación."""
import fnmatch
import os

import requests

HF = "https://huggingface.co"
CHUNK = 1024 * 1024


def list_files(repo: str) -> list:
    resp = requests.get(f"{HF}/api/models/{repo}", timeout=20)
    if resp.status_code == 404:
        raise RuntimeError(f"No existe el repositorio {repo} en Hugging Face")
    if resp.status_code in (401, 403):
        raise RuntimeError(f"El repositorio {repo} pide iniciar sesión (modelo restringido)")
    resp.raise_for_status()
    return [s["rfilename"] for s in resp.json().get("siblings", [])]


def pick(files: list, pattern: str, exclude: str = None, prefer=("Q4_K_M", "q4_k_m", "Q8_0", "f16", "F16")):
    matches = [f for f in files if f.lower().endswith(".gguf") and fnmatch.fnmatch(os.path.basename(f), pattern)]
    if exclude:
        matches = [f for f in matches if not fnmatch.fnmatch(os.path.basename(f), exclude)]
    if not matches:
        return None
    for token in prefer:
        for f in matches:
            if token in f:
                return f
    return sorted(matches, key=len)[0]


def download_file(repo: str, filename: str, dest: str, progress=None, should_stop=lambda: False) -> str:
    """Baja repo/filename a dest. Si se interrumpe, la siguiente vez continúa donde quedó."""
    if os.path.exists(dest):
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    done = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"Range": f"bytes={done}-"} if done else {}
    url = f"{HF}/{repo}/resolve/main/{filename}"
    with requests.get(url, headers=headers, stream=True, timeout=(10, 120), allow_redirects=True) as resp:
        if resp.status_code == 416:      # ya estaba completo
            os.replace(part, dest)
            return dest
        resp.raise_for_status()
        if done and resp.status_code != 206:
            done = 0                     # el servidor no permite continuar: se empieza de nuevo
        total = done + int(resp.headers.get("Content-Length", 0) or 0)
        with open(part, "ab" if done else "wb") as f:
            for chunk in resp.iter_content(CHUNK):
                if should_stop():
                    raise RuntimeError("Descarga cancelada (se continuará la próxima vez)")
                f.write(chunk)
                done += len(chunk)
                if progress:
                    gb = done / 1024 ** 3
                    label = f"{os.path.basename(filename)}: {gb:.2f} GB"
                    progress(label + (f" de {total / 1024 ** 3:.2f} GB" if total else ""),
                             (done / total) if total else None)
    os.replace(part, dest)
    return dest
