"""Un turno completo de conversación, en un hilo aparte para no congelar la ventana."""
import base64
import os
from dataclasses import dataclass, field

import requests
from PySide6.QtCore import QThread, Signal

from core import context as ctxlib
from core import documents, honesty
from core.auto_context import WebResult, enrich_with_web, explicit_web
from core.brains.base import Turn
from core.engine.errors import Cancelled, EngineError, ModelMissing
from core.model_registry import ROLE_BY_KEY
from core.personality import build_system_prompt, build_vision_prompt
from core.router import resolve_local_model, route
from core.summarizer import make_local_summarizer
from core.tasks import pick_role
from core.tool_guard import clean_history
from core.tool_selector import ALL_NAMES, select_tools


def friendly_error(e: Exception) -> str:
    name = type(e).__name__
    if name == "OllamaUnavailable":
        return "No pude conectar con Ollama Cloud. Revisa tu internet o elige otro cerebro."
    if isinstance(e, EngineError):
        return str(e)
    if isinstance(e, ModelMissing):
        role = ROLE_BY_KEY.get(e.role, {}).get("label", "esta tarea")
        return f"Falta descargar el modelo {e.model} ({role.lower()}). Lo encuentras en Ajustes → Modelos."
    if isinstance(e, requests.Timeout) or name in ("APITimeoutError", "ReadTimeout"):
        return "El servicio en la nube tardó demasiado en responder. Inténtalo de nuevo."
    if name == "AuthenticationError":
        return "El servicio rechazó tu API key. Revísala en Ajustes → Cerebro."
    if name == "APIConnectionError":
        return "No pude conectar con el servicio en la nube. Revisa tu internet."
    if isinstance(e, ImportError):
        if "llama_cpp" in str(e):
            return "Falta el motor de modelos (llama-cpp-python). Reinstala JARVIS."
        return f"Falta una librería: {e}. Reinstala JARVIS."
    return f"{name}: {e}"


@dataclass
class TurnResult:
    text: str
    notes: list
    trusted: bool
    model: str
    role: str
    images: list = field(default_factory=list)     # rutas de imágenes generadas
    paths: list = field(default_factory=list)      # archivos creados o editados
    truncated: bool = False


class TurnWorker(QThread):
    delta = Signal(str)
    reset = Signal()
    progress = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, text, files, ctx, cfg, api_keys, tool_executor):
        super().__init__()
        self.text, self.files, self.ctx = text or "", list(files or []), ctx
        self.cfg, self.api_keys, self.tool_executor = cfg, api_keys, tool_executor
        self.cancelled = False

    def run(self):
        try:
            result = self._turn()
            if not self.cancelled:
                self.finished_ok.emit(result)
        except Cancelled:
            pass
        except Exception as e:
            if not self.cancelled:
                self.failed.emit(friendly_error(e))

    def _stop(self) -> bool:
        return self.cancelled

    # ---------- archivos ----------
    def _prepare_files(self, local: bool):
        """Convierte los archivos en (mensaje, imágenes, notas) para el modelo que vaya a responder."""
        notes, images, prefix = [], [], []
        visuals = [f for f in self.files if f["kind"] in ("image", "video")]
        docs = [f for f in self.files if f["kind"] == "text"]
        reused = [f["filename"] for f in self.files if f.get("reused")]
        if reused:
            notes.append(f"🔁 Seguí usando {', '.join(reused)}")

        for f in visuals[-4:]:
            if f["kind"] == "image":
                images.append((f["base64"], f["mime"]))
                prefix.append(f"Imagen {len(images)}: «{f['filename']}».")
                continue
            self.progress.emit("Viendo el video…")
            from core.video_reader import contact_sheet
            if not os.path.exists(f["path"]):
                raise EngineError(f"Ya no encuentro el video {f['filename']}: parece que se movió o se borró.")
            sheet = contact_sheet(f["path"])
            images.append((sheet["base64"], sheet["mime"]))
            prefix.append(f"Imagen {len(images)}: {len(sheet['times'])} fotogramas del video «{f['filename']}» "
                          f"({sheet['seconds']:.0f} s), de izquierda a derecha y de arriba abajo, "
                          f"con su tiempo ({', '.join(sheet['times'])}).")
            notes.append(f"🎞 Analicé {len(sheet['times'])} fotogramas repartidos, no el video completo")

        message = self.text or ("Describe lo que ves con detalle." if visuals else "")
        if docs:
            self.progress.emit("Leyendo el documento…" if len(docs) == 1 else "Leyendo los documentos…")
            summarize = None
            if local:
                try:
                    summarize = make_local_summarizer(resolve_local_model(self.cfg, "documents")[2][0], self._stop)
                except ModelMissing:
                    pass
            budget = documents.LOCAL_BUDGET if local else documents.CLOUD_BUDGET
            budget //= (2 if images else 1) * len(docs)
            for d in docs:
                body, doc_notes = documents.extract(self.text, d, budget, summarize)
                prefix.append(body)
                notes += doc_notes
            message = message or "Explícame de qué trata."
        if self.cancelled:
            raise Cancelled()
        if prefix:
            message = f"{message}\n\n" + "\n\n".join(prefix)
        return message, images, notes

    # ---------- turno ----------
    def _turn(self) -> TurnResult:
        cfg, ctx = self.cfg, self.ctx
        local = cfg.get("backend", "local") == "local"
        web_on = cfg.get("web_search_enabled", True)
        follow = ctxlib.is_followup(self.text)
        message, images, notes = self._prepare_files(local)

        # La app busca sola en internet cuando la pregunta es sobre algo actual
        web = WebResult()
        if not self.files or explicit_web(self.text):
            self.progress.emit("Pensando…")
            asked = [m["content"] for m in ctx.history if m["role"] == "user"]
            web = enrich_with_web(self.text, getattr(self.tool_executor, "web_tools", None), asked, follow, local,
                                  self.progress.emit, cfg.get("web_mode", "always") == "always")
            message += web.text
            if web.query:
                notes.append(f"🔎 Busqué: {web.query}")

        role = cfg.get("force_role") or pick_role(self.text, self.files, ctx.last_role if follow else "")
        history = clean_history(ctx.history, ALL_NAMES)
        if images and local:
            system = build_vision_prompt() + ctx.system_block()
        else:
            system = build_system_prompt(cfg.get("personality_prompt", ""), web_on, self.text) + ctx.system_block()
        recorder = honesty.RecordingExecutor(self.tool_executor, self.progress.emit, self._stop)
        turn = Turn(message=message, system=system, executor=recorder, history=history, images=images,
                    tools=[] if (images and local) else select_tools(self.text, history, web_on, follow),
                    user_text=self.text, on_text=self.delta.emit, on_reset=self.reset.emit, should_stop=self._stop)
        self.progress.emit("Mirando la imagen…" if images else "Pensando…")
        result = route(turn, cfg, self.api_keys, role)
        reply, trusted = result.text, True

        claims = honesty.unbacked_claims(reply, recorder)
        if claims and not self.cancelled:
            self.reset.emit()
            self.progress.emit("Verificando lo que hice…")
            turn.message = honesty.retry_message(message, claims)
            result = route(turn, cfg, self.api_keys, role)
            reply = result.text
            claims = honesty.unbacked_claims(reply, recorder)
            if claims:
                reply, trusted = honesty.flagged_reply(reply, claims), False

        # Lo que se ve bajo la respuesta lo escribe la app con lo que pasó de verdad, no el modelo
        notes = result.notes + notes + honesty.action_notes(recorder)
        notes += honesty.source_notes(self.text, recorder, web.urls, web.status, self.files,
                                      cfg.get("label_sources", True), bool(ctx.history))
        if turn.truncated:
            notes.append("✂ La respuesta se cortó por larga: escribe «continúa»")
        images_made, paths = honesty.created_files(recorder)
        return TurnResult(reply or "(El modelo no devolvió texto.)", notes, trusted, result.model,
                          result.role, images_made, paths, turn.truncated)


class SummaryWorker(QThread):
    """Resume lo viejo de la conversación mientras no estás usando el modelo. Se cancela si escribes."""
    done = Signal(int, str, int)

    def __init__(self, chat_id, previous, text, upto, model_path):
        super().__init__()
        self.chat_id, self.previous, self.text, self.upto, self.model_path = chat_id, previous, text, upto, model_path
        self.cancelled = False

    def run(self):
        from core.engine.llm_engine import ENGINE
        body = (f"Resumen anterior:\n{self.previous}\n\nLo nuevo:\n" if self.previous else "") + self.text
        try:
            summary = ENGINE.complete(self.model_path, ctxlib.SUMMARY_PROMPT + body, should_stop=lambda: self.cancelled)
        except Exception:
            return       # sin resumen no pasa nada: el contexto usa los apuntes cortos
        if summary.strip() and not self.cancelled:
            self.done.emit(self.chat_id, summary.strip()[:2500], self.upto)


def image_attachment(path: str) -> dict:
    """Una imagen generada pasa a ser parte del chat: después puedes preguntar por ella."""
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    name = os.path.basename(path)
    return {"kind": "image", "filename": name, "base64": data, "path": path, "preview_text": name,
            "mime": "image/png" if name.lower().endswith(".png") else "image/jpeg"}
