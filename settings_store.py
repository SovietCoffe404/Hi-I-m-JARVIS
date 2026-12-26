import json
import os

import keyring

from core.app_paths import get_data_dir
from core.personality import DEFAULT_PERSONALITY

SERVICE = "jarvis_windows"
CONFIG_FILE = "jarvis_config.json"

# Modelo asignado a cada tarea (se eligen en la pestaña Modelos)
DEFAULT_ROLES = {
    "general": "qwen2.5-7b",
    "code": "qwen2.5-coder-7b",
    "vision": "qwen2.5-vl-3b",
    "documents": "qwen2.5-7b",
    "image_gen": "stabilityai/sd-turbo",
    "speech": "base",
}

DEFAULTS = {
    "backend": "local",
    "roles": dict(DEFAULT_ROLES),
    "auto_route": True,           # elegir modelo según la tarea
    "use_gpu": True,              # usar la GPU si la versión del motor la soporta
    "max_ctx": 16384,             # contexto máximo para modelos locales
    "models_dir": "",             # vacío = carpeta 'modelos' dentro de los datos de JARVIS
    "ollama_cloud_model": "gpt-oss:20b-cloud",
    "ollama_cloud_vision_model": "qwen3-vl:235b-cloud",
    "claude_model": "claude-sonnet-5-6",
    "openai_model": "gpt-4o",
    "home_assistant_url": "",
    "voice_enabled": True,
    "mic_name": "",               # vacío = el predeterminado de Windows
    "voice_name": "es-MX-JorgeNeural",
    "voice_rate": "+0%",
    "auto_speak_max_chars": 400,
    "quiet_hours_enabled": False,
    "quiet_start": "23:00",
    "quiet_end": "07:00",
    "web_search_enabled": True,
    "web_mode": "always",         # always: internet primero; needed: solo cuando hace falta
    "label_sources": True,        # marcar respuestas que salen del entrenamiento
    "theme": "cyan",              # color de acento
    "appearance": "dark",         # dark, light o system
    "text_size": 14,
    "sidebar_open": True,
    "force_role": "",             # vacío = automático; o general, code, documents
    "user_name": "",
    "personality_prompt": DEFAULT_PERSONALITY,
}


def _config_path() -> str:
    return os.path.join(get_data_dir(), CONFIG_FILE)


def save_api_key(provider: str, key: str):
    keyring.set_password(SERVICE, f"{provider}_api_key", key or "")


def get_api_key(provider: str):
    try:
        return keyring.get_password(SERVICE, f"{provider}_api_key")
    except Exception:
        return None


def save_config(config: dict):
    """Los ajustes van a un JSON; el token de Home Assistant y las API keys, al llavero de Windows."""
    data = dict(config)
    token = data.pop("home_assistant_token", None)
    if token is not None and token != (get_api_key("home_assistant") or ""):
        save_api_key("home_assistant", token)
    tmp = _config_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _config_path())


def update_config(**changes):
    cfg = get_config()
    cfg.update(changes)
    save_config(cfg)
    return cfg


def _load_saved() -> dict:
    path = _config_path()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}
    # Migración desde versiones que guardaban todo en el llavero
    try:
        raw = keyring.get_password(SERVICE, "config")
        if raw:
            old = json.loads(raw)
            if old.get("home_assistant_token"):
                save_api_key("home_assistant", old["home_assistant_token"])
            return old
    except Exception:
        pass
    return {}


def _migrate(saved: dict) -> dict:
    roles = dict(DEFAULT_ROLES)
    roles.update(saved.get("roles") or {})
    # Versiones anteriores: un solo modelo local y uno de visión
    if "roles" not in saved:
        if saved.get("local_model"):
            roles["general"] = saved["local_model"]
            roles["documents"] = saved["local_model"]
        if saved.get("local_vision_model"):
            roles["vision"] = saved["local_vision_model"]
    from core.model_registry import LEGACY_NAMES
    roles = {k: LEGACY_NAMES.get(v, v) for k, v in roles.items()}   # nombres de Ollama -> modelos integrados
    old_keys = ("local_model", "local_vision_model", "home_assistant_token", "auto_start_ollama", "stop_ollama_on_exit")
    saved = {k: v for k, v in saved.items() if k not in old_keys}
    saved["roles"] = roles
    return saved


def get_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))  # copia profunda
    cfg.update(_migrate(_load_saved()))
    cfg["home_assistant_token"] = get_api_key("home_assistant") or ""
    return cfg


def is_first_run() -> bool:
    return not os.path.exists(_config_path())
