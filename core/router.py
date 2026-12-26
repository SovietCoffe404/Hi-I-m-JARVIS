"""Elige el modelo de cada mensaje y le entrega el mismo contexto a cualquiera."""
from dataclasses import dataclass, field

from core import model_registry
from core.app_paths import get_models_dir
from core.brains.base import Turn
from core.engine.errors import ModelMissing
from core.tasks import ROLE_LABELS

BACKENDS = {"local": "Local", "ollama_cloud": "Ollama Cloud", "claude": "Claude", "openai": "OpenAI"}


@dataclass
class RouteResult:
    text: str
    model: str
    role: str
    notes: list = field(default_factory=list)


def resolve_local_model(cfg: dict, role: str):
    """Archivos del modelo local para esta tarea. Si falta, usa el de chat (salvo imágenes, que lo necesitan).
    Devuelve (nombre, rol_usado, archivos, notas)."""
    roles = cfg.get("roles", {})
    models_dir = get_models_dir(cfg)
    if not cfg.get("auto_route", True) and role != "vision":
        role = "general"
    wanted = roles.get(role) or roles.get("general")
    files = model_registry.local_files(role, wanted, models_dir)
    if files:
        return wanted, role, files, []
    general = roles.get("general")
    if role != "vision":
        files = model_registry.local_files("general", general, models_dir)
        if files:
            return general, "general", files, [
                f"ℹ Usé {general}: el modelo de {ROLE_LABELS.get(role, role)} ({wanted}) no está descargado."]
    raise ModelMissing(wanted, role)


def cloud_model(cfg: dict, has_images: bool) -> str:
    backend = cfg.get("backend")
    if backend == "ollama_cloud":
        return cfg["ollama_cloud_vision_model"] if has_images else cfg["ollama_cloud_model"]
    return cfg.get(f"{backend}_model", "")


def route(turn: Turn, cfg: dict, api_keys: dict, role: str = "general") -> RouteResult:
    backend = cfg.get("backend", "local")
    if backend == "local":
        from core.brains import local_brain
        name, used, files, notes = resolve_local_model(cfg, "vision" if turn.images else role)
        if turn.images:
            return RouteResult(local_brain.run_vision(turn, files), name, used, notes)
        turn.max_tokens = 3072 if used == "code" else 1536
        return RouteResult(local_brain.run_text(turn, files[0]), name, used, notes)

    model = cloud_model(cfg, bool(turn.images))
    if backend == "ollama_cloud":
        from core.brains.ollama_cloud_brain import run
        if turn.images:
            turn.tools = []      # sus modelos de visión no suelen aceptar herramientas
    elif backend == "claude":
        from core.brains.claude_brain import run
    else:
        from core.brains.openai_brain import run
    return RouteResult(run(turn, api_keys.get(backend), model), model, "vision" if turn.images else role)
