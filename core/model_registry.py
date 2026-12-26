"""Un modelo para cada tarea.

Cada tarea (rol) tiene un catálogo de modelos probados. JARVIS recomienda el mejor que tu PC
mueve con fluidez, lo descarga de Hugging Face y lo guarda en su carpeta de modelos.
Todo corre dentro de JARVIS: no hace falta Ollama ni ningún otro programa.
"""
import json
import os
import re

ROLES = [
    {"key": "general", "label": "Chat y acciones", "engine": "llm",
     "desc": "Conversación y uso de herramientas (archivos, apps, web, casa)."},
    {"key": "code", "label": "Programación", "engine": "llm",
     "desc": "Código, scripts, firmware y depuración."},
    {"key": "vision", "label": "Imágenes y video", "engine": "vlm",
     "desc": "Describir fotos, capturas, planos y fotogramas de video."},
    {"key": "documents", "label": "Documentos", "engine": "llm",
     "desc": "Leer, resumir y responder sobre PDFs y archivos largos."},
    {"key": "image_gen", "label": "Generar imágenes", "engine": "hf",
     "desc": "Crear imágenes a partir de una descripción."},
    {"key": "speech", "label": "Reconocimiento de voz", "engine": "whisper",
     "desc": "Convertir lo que dices al micrófono en texto."},
]
ROLE_BY_KEY = {r["key"]: r for r in ROLES}


def _gguf(name, repo, params, size, ram, vram, note, **extra):
    return {"name": name, "repo": repo, "file": "*Q4_K_M.gguf", "params_b": params, "size_gb": size,
            "min_ram": ram, "min_vram": vram, "note": note, **extra}


# Modelos GGUF (formato de llama.cpp) en Hugging Face, cuantizados a Q4_K_M
CATALOG = {
    "general": [
        _gguf("qwen2.5-3b", "bartowski/Qwen2.5-3B-Instruct-GGUF", 3, 1.9, 8, 3, "Muy rápido; para PCs modestas."),
        _gguf("qwen2.5-7b", "bartowski/Qwen2.5-7B-Instruct-GGUF", 7, 4.7, 16, 6,
              "El mejor equilibrio en CPU; usa bien las herramientas."),
        _gguf("llama3.1-8b", "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF", 8, 4.9, 16, 6, "Alternativa sólida.", alt=True),
        _gguf("qwen2.5-14b", "bartowski/Qwen2.5-14B-Instruct-GGUF", 14, 9.0, 32, 12, "Más preciso, lento sin GPU."),
    ],
    "code": [
        _gguf("qwen2.5-coder-3b", "bartowski/Qwen2.5-Coder-3B-Instruct-GGUF", 3, 1.9, 8, 3, "Rápido para scripts cortos."),
        _gguf("qwen2.5-coder-7b", "bartowski/Qwen2.5-Coder-7B-Instruct-GGUF", 7, 4.7, 16, 6,
              "Muy bueno en código para su tamaño."),
        _gguf("qwen2.5-coder-14b", "bartowski/Qwen2.5-Coder-14B-Instruct-GGUF", 14, 9.0, 32, 12,
              "Mejor calidad, necesita GPU para ir fluido."),
    ],
    "vision": [
        _gguf("qwen2.5-vl-3b", "ggml-org/Qwen2.5-VL-3B-Instruct-GGUF", 3, 3.2, 8, 4,
              "Rápido y bueno leyendo texto en imágenes (OCR).", mmproj="mmproj*", handler="qwen2.5-vl"),
        _gguf("qwen2.5-vl-7b", "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF", 7, 6.0, 16, 8,
              "Más detalle; lento en CPU.", mmproj="mmproj*", handler="qwen2.5-vl"),
    ],
    "documents": [
        _gguf("llama3.2-3b", "bartowski/Llama-3.2-3B-Instruct-GGUF", 3, 2.0, 8, 3, "Rápido para resumir textos largos."),
        _gguf("qwen2.5-7b", "bartowski/Qwen2.5-7B-Instruct-GGUF", 7, 4.7, 16, 6,
              "Más preciso; si es el mismo que el de chat no ocupa memoria extra."),
    ],
    "image_gen": [
        {"name": "stabilityai/sd-turbo", "params_b": 1, "size_gb": 2.6, "min_ram": 8, "min_vram": 4,
         "note": "512 px en segundos; funciona en CPU."},
        {"name": "stabilityai/sdxl-turbo", "params_b": 3, "size_gb": 7.0, "min_ram": 32, "min_vram": 8, "gpu_only": True,
         "note": "Mejor calidad; lento sin GPU."},
    ],
    "speech": [
        {"name": "tiny", "params_b": 0.04, "size_gb": 0.07, "min_ram": 4, "min_vram": 1, "note": "Instantáneo, se equivoca más."},
        {"name": "base", "params_b": 0.07, "size_gb": 0.14, "min_ram": 8, "min_vram": 1, "note": "Buen equilibrio."},
        {"name": "small", "params_b": 0.24, "size_gb": 0.46, "min_ram": 16, "min_vram": 2,
         "note": "Entiende mejor el español; algo más lento."},
    ],
}

# Nombres de Ollama de versiones anteriores -> nombres nuevos
LEGACY_NAMES = {
    "qwen2.5:3b": "qwen2.5-3b", "qwen2.5:7b": "qwen2.5-7b", "qwen2.5:14b": "qwen2.5-14b",
    "llama3.1:8b": "llama3.1-8b", "llama3.2:3b": "llama3.2-3b",
    "qwen2.5-coder:3b": "qwen2.5-coder-3b", "qwen2.5-coder:7b": "qwen2.5-coder-7b",
    "qwen2.5-coder:14b": "qwen2.5-coder-14b", "qwen2.5vl:3b": "qwen2.5-vl-3b", "qwen2.5vl:7b": "qwen2.5-vl-7b",
    "llama3.2-vision": "qwen2.5-vl-3b", "gemma3:4b": "qwen2.5-vl-3b",
}

CPU_MAX_PARAMS = 8   # en CPU, por encima de ~8B las respuestas tardan demasiado


def catalog_entry(role: str, name: str):
    for entry in CATALOG.get(role, []):
        if entry["name"] == name:
            return entry
    return None


def spec_for(role: str, name: str):
    """Ficha del modelo: del catálogo, o un repositorio de Hugging Face escrito a mano (usuario/repo-GGUF)."""
    entry = catalog_entry(role, name)
    if entry:
        return entry
    for entries in CATALOG.values():   # el mismo modelo puede estar en otra tarea
        for e in entries:
            if e["name"] == name and e.get("repo"):
                return e
    if name and "/" in name and ROLE_BY_KEY[role]["engine"] in ("llm", "vlm"):
        spec = {"name": name, "repo": name, "file": "*Q4_K_M.gguf"}
        if ROLE_BY_KEY[role]["engine"] == "vlm":
            spec.update(mmproj="mmproj*", handler="mtmd")
        return spec
    return None


def recommend(profile: dict) -> dict:
    """Mejor modelo de cada tarea que tu equipo mueve con fluidez."""
    ram = profile.get("ram_gb", 0)
    vram = profile.get("vram_gb", 0)
    gpu = profile.get("has_gpu", False)
    picks = {}
    for role, entries in CATALOG.items():
        fitting = []
        for e in entries:
            if e.get("alt") or (e.get("gpu_only") and not gpu):
                continue  # opciones alternativas: se pueden elegir a mano
            if gpu:
                ok = vram >= e["min_vram"]
            else:
                ok = ram >= e["min_ram"] and e["params_b"] <= CPU_MAX_PARAMS
            if ok:
                fitting.append(e)
        if role == "vision" and not gpu:
            # en CPU las imágenes son lo más lento: se prefiere el modelo ligero
            fitting = [e for e in fitting if e["params_b"] <= 4] or fitting
        best = max(fitting, key=lambda e: e["params_b"]) if fitting else entries[0]
        picks[role] = best["name"]
    # Documentos con el mismo modelo del chat: no se carga otro modelo en memoria (más rápido)
    if catalog_entry("documents", picks["general"]):
        picks["documents"] = picks["general"]
    return picks


# ---------------- Modelos de texto e imagen (GGUF) ----------------
def llm_dir(models_dir: str, name: str) -> str:
    return os.path.join(models_dir, "llm", re.sub(r"[^\w.-]", "__", name))


def local_files(role: str, name: str, models_dir: str):
    """(ruta_modelo, ruta_mmproj o None, handler) si está descargado; si no, None."""
    folder = llm_dir(models_dir, name)
    manifest = os.path.join(folder, "manifest.json")
    if not os.path.exists(manifest):
        return None
    try:
        with open(manifest, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    model = os.path.join(folder, data["model_file"])
    mmproj = os.path.join(folder, data["mmproj_file"]) if data.get("mmproj_file") else None
    if not os.path.exists(model) or (mmproj and not os.path.exists(mmproj)):
        return None
    if ROLE_BY_KEY[role]["engine"] == "vlm" and not mmproj:
        return None   # un modelo sin proyector de imágenes no sirve para visión
    return model, mmproj, data.get("handler")


def download_llm(role: str, name: str, models_dir: str, progress=None, should_stop=lambda: False):
    from core.engine import downloader
    spec = spec_for(role, name)
    if not spec:
        raise RuntimeError(f"No conozco el modelo «{name}». Elige uno de la lista o escribe un repo de "
                           "Hugging Face con formato usuario/modelo-GGUF.")
    if progress:
        progress(f"{name}: buscando archivos…", None)
    files = downloader.list_files(spec["repo"])
    model_file = downloader.pick(files, spec["file"], exclude="mmproj*") or downloader.pick(files, "*.gguf", exclude="mmproj*")
    if not model_file:
        raise RuntimeError(f"{spec['repo']} no tiene archivos GGUF")
    mmproj_file = downloader.pick(files, spec["mmproj"], prefer=("f16", "F16", "Q8_0")) if spec.get("mmproj") else None
    if spec.get("mmproj") and not mmproj_file:
        raise RuntimeError(f"{spec['repo']} no trae el proyector de imágenes (mmproj)")
    folder = llm_dir(models_dir, name)
    for f in filter(None, [model_file, mmproj_file]):
        downloader.download_file(spec["repo"], f, os.path.join(folder, os.path.basename(f)), progress, should_stop)
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"repo": spec["repo"], "model_file": os.path.basename(model_file),
                   "mmproj_file": os.path.basename(mmproj_file) if mmproj_file else None,
                   "handler": spec.get("handler")}, fh, indent=2)


def installed_llms(models_dir: str) -> list:
    root = os.path.join(models_dir, "llm")
    if not os.path.isdir(root):
        return []
    return sorted(d.replace("__", "/") for d in os.listdir(root)
                  if os.path.exists(os.path.join(root, d, "manifest.json")))


# ---------------- Imágenes (Hugging Face) y voz (Whisper) ----------------
def hf_cache_dir(models_dir: str) -> str:
    return os.path.join(models_dir, "huggingface")


def hf_installed(repo: str, models_dir: str) -> bool:
    snap = os.path.join(hf_cache_dir(models_dir), "models--" + repo.replace("/", "--"), "snapshots")
    return os.path.isdir(snap) and any(os.scandir(snap))


def download_hf(repo: str, models_dir: str, progress=None) -> None:
    if progress:
        progress(f"{repo}: descargando (puede tardar varios minutos)…", None)
    try:
        from diffusers import DiffusionPipeline
        DiffusionPipeline.download(repo, cache_dir=hf_cache_dir(models_dir))
    except ImportError:
        from huggingface_hub import snapshot_download
        snapshot_download(repo, cache_dir=hf_cache_dir(models_dir))


def whisper_dir(models_dir: str) -> str:
    return os.path.join(models_dir, "whisper")


def whisper_installed(size: str, models_dir: str) -> bool:
    return os.path.exists(os.path.join(whisper_dir(models_dir), f"{size}.pt"))


def download_whisper(size: str, models_dir: str, progress=None) -> None:
    if progress:
        progress(f"whisper {size}: descargando…", None)
    import whisper
    root = whisper_dir(models_dir)
    os.makedirs(root, exist_ok=True)
    if hasattr(whisper, "_download") and size in getattr(whisper, "_MODELS", {}):
        whisper._download(whisper._MODELS[size], root, False)
    else:
        whisper.load_model(size, download_root=root, device="cpu")


# ---------------- Estado unificado ----------------
def role_status(role: str, name: str, models_dir: str) -> str:
    """'ok' o 'missing'."""
    engine = ROLE_BY_KEY[role]["engine"]
    if engine == "hf":
        return "ok" if hf_installed(name, models_dir) else "missing"
    if engine == "whisper":
        return "ok" if whisper_installed(name, models_dir) else "missing"
    return "ok" if local_files(role, name, models_dir) else "missing"


def download(role: str, name: str, models_dir: str, progress=None, should_stop=lambda: False) -> None:
    engine = ROLE_BY_KEY[role]["engine"]
    if engine == "hf":
        download_hf(name, models_dir, progress)
    elif engine == "whisper":
        download_whisper(name, models_dir, progress)
    else:
        download_llm(role, name, models_dir, progress, should_stop)
