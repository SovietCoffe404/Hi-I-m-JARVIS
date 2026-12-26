"""JARVIS 2.0: une la ventana, las conversaciones, el contexto y los modelos."""
import getpass
import re
import sys
from datetime import datetime, time as dtime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog

from audio.player import AudioPlayer
from audio.speech_worker import SpeechWorker
from audio.transcribe_worker import TranscribeWorker
from audio.voice_manager import NoMicrophone, VoiceManager
from core import context as ctxlib
from core import model_registry
from core.app_paths import get_models_dir
from core.audit_log import AuditLogger
from core.confirmation import ConfirmationBridge
from core.conversations import ConversationStore, make_title
from core.engine.errors import ModelMissing
from core.engine.llm_engine import ENGINE
from core.router import BACKENDS, resolve_local_model
from core.system_info import IS_WINDOWS
from core.text_utils import strip_code_blocks
from core.worker import SummaryWorker, TurnWorker, image_attachment
from settings_store import get_api_key, get_config, update_config
from tools.dev_tools import DevTools
from tools.image_generator import ImageGenerator
from tools.project_manager import ProjectManager
from tools.smart_home_client import SmartHomeClient
from tools.system_tools import SystemTools
from tools.tool_executor import ToolExecutor
from tools.web_tools import WebTools
from ui.main_window import MainWindow
from ui.settings_page import SettingsPage
from ui.theme import THEME

if IS_WINDOWS:
    from tools.windows_controller import WindowsController as SystemController
else:
    from tools.linux_controller import LinuxController as SystemController


class JarvisApp:
    def __init__(self):
        self.store = ConversationStore()
        self.chat_id = None                 # se crea al mandar el primer mensaje
        self.worker = self.summarizer = None
        self._old = []                      # hilos cancelados que todavía están terminando
        self._live = None
        self._recording = False
        self._transcriber = self._speech = None
        self._speaking = self._voice_warned = False
        self._reload_config()

        self.confirmation = ConfirmationBridge()
        self.web_tools = WebTools(is_enabled=lambda: self.cfg.get("web_search_enabled", True))
        models_dir = get_models_dir(self.cfg)
        self.image_generator = ImageGenerator(self.cfg["roles"]["image_gen"], model_registry.hf_cache_dir(models_dir))
        self.voice = VoiceManager(self.cfg["roles"]["speech"], model_registry.whisper_dir(models_dir))
        self.smart_home = SmartHomeClient(self.cfg.get("home_assistant_url"), self.cfg.get("home_assistant_token"))
        self.tool_executor = ToolExecutor(
            SystemController(), self.smart_home, DevTools(), self.image_generator, ProjectManager(),
            self.confirmation, AuditLogger(), self.store, self.web_tools, SystemTools())
        self.player = AudioPlayer()
        self.player.finished.connect(self._voice_ended)
        self.player.failed.connect(lambda m: self._voice_ended(f"No pude reproducir el audio: {m}"))

        THEME.apply(self.cfg["appearance"], self.cfg["theme"], self.cfg["text_size"])
        self.settings = SettingsPage(self.store, self.web_tools, self.voice)
        self.window = MainWindow(self.settings)
        self.chat, self.side = self.window.chat, self.window.sidebar
        self.composer = self.chat.composer
        self._connect()
        self.window.set_sidebar(self.cfg.get("sidebar_open", True))
        self._apply_config()
        self.new_chat()
        QTimer.singleShot(300, self._startup_check)

    def _connect(self):
        s, c = self.side, self.composer
        s.new_chat.connect(self.new_chat)
        s.chat_opened.connect(self.open_chat)
        s.chat_deleted.connect(self.delete_chat)
        s.chat_exported.connect(self.export_chat)
        s.chat_renamed.connect(self.rename_chat)
        s.chat_pinned.connect(lambda i, p: (self.store.pin_chat(i, p), self.refresh_chats()))
        s.searched.connect(lambda _: self.refresh_chats())
        c.send.connect(self.send)
        c.stop.connect(self.stop)
        c.mic.connect(self.toggle_mic)
        c.web_toggled.connect(lambda on: self._quick(web_search_enabled=on))
        c.model_chosen.connect(self._choose_model)
        c.drop_context.connect(self._drop_context)
        self.chat.speak_toggled.connect(self._toggle_voice)
        self.chat.setup.start.connect(self._setup_models)
        self.chat.setup.cancel.connect(lambda: self.settings.models.cancel())
        self.settings.changed.connect(self._apply_config)
        self.settings.preview_voice.connect(lambda: self.speak("Hola, soy JARVIS. Así sueno."))
        self.settings.models.progress_changed.connect(self._on_download_progress)
        self.settings.models.downloads_finished.connect(self._on_downloads_finished)
        self.window.sidebar_changed.connect(lambda v: update_config(sidebar_open=v))
        self.confirmation.connect_view(self._show_confirmation)

    # ---------- ajustes ----------
    def _reload_config(self):
        self.cfg = get_config()
        self.api_keys = {k: get_api_key(k) for k in ("ollama_cloud", "claude", "openai")}
        ENGINE.configure(n_ctx=int(self.cfg.get("max_ctx", 16384)), gpu_layers=-1 if self.cfg.get("use_gpu", True) else 0)

    def _apply_config(self):
        self._reload_config()
        cfg, models_dir = self.cfg, get_models_dir(self.cfg)
        self.image_generator.configure(cfg["roles"]["image_gen"], model_registry.hf_cache_dir(models_dir))
        self.voice.configure(cfg["roles"]["speech"], model_registry.whisper_dir(models_dir), cfg.get("mic_name", ""))
        self.smart_home.configure(cfg.get("home_assistant_url"), cfg.get("home_assistant_token"))
        look = (cfg["appearance"], cfg["theme"], cfg["text_size"])
        if look != getattr(self, "_look", None):
            self._look = look
            THEME.apply(*look)
        self.composer.apply_config(cfg)
        self.chat.set_speak(cfg.get("voice_enabled", True))
        self.chat.hello.setText(self._greeting())

    def _quick(self, **changes):
        update_config(**changes)
        self._apply_config()

    def _name(self) -> str:
        if self.cfg.get("user_name"):
            return self.cfg["user_name"]
        try:
            name = re.split(r"[\W\d_]", getpass.getuser())[0]
        except Exception:
            return ""
        return "" if name.lower() in ("", "root", "user", "admin", "administrator", "usuario") else name.capitalize()

    def _greeting(self):
        from ui.chat_page import greeting
        return greeting(self._name())

    def _choose_model(self, backend, role):
        self._quick(backend=backend, force_role=role)
        if backend != "local" and not self.api_keys.get(backend):
            self.window.toast.show_message(f"Falta tu API key de {BACKENDS[backend]}.", "Agregarla",
                                           lambda: self.window.show_settings("brain"))

    # ---------- primer arranque ----------
    def _startup_check(self):
        self.refresh_setup()

    def refresh_setup(self):
        """Muestra la tarjeta de preparación si falta el modelo de chat."""
        if self.cfg.get("backend", "local") != "local":
            self.chat.setup.hide()
            return
        ok, detail = ENGINE.available()
        if not ok:
            self.window.toast.show_message(f"No pude iniciar el motor de modelos: {detail}", ms=9000)
            return
        models = self.settings.models
        ready = model_registry.local_files("general", self.cfg["roles"].get("general"), get_models_dir(self.cfg))
        if ready or models._download is not None:
            self.chat.setup.setVisible(not ready)
            return
        self.chat.setup.set_idle("Buscando los mejores para tu equipo…")
        self.chat.setup.show()
        models.refresh(then=self._describe_setup)

    def _describe_setup(self):
        models = self.settings.models
        models.recommend()
        self.chat.setup.set_idle(
            f"Se descargan una sola vez (unos {models.missing_size()} GB) y después todo funciona en tu PC, sin instalar "
            "nada más. Si se corta la descarga, continúa donde quedó.")

    def _setup_models(self):
        self.settings.models.download_missing()

    def _on_download_progress(self, text, fraction):
        if self.chat.setup.isVisible() or self.chat.setup.isVisibleTo(self.chat):
            self.chat.setup.set_progress(text, fraction)

    def _on_downloads_finished(self, ok, text):
        self.chat.setup.set_idle(text)
        if ok:
            self.chat.setup.hide()
            self.window.toast.show_message("Los modelos están listos.")

    # ---------- conversaciones ----------
    def refresh_chats(self):
        query = self.side.search.text()
        self.side.set_chats(self.store.list_chats(query), bool(query.strip()))
        self.side.set_active(self.chat_id)

    def new_chat(self):
        self.stop()
        self.stop_speaking()
        self.chat_id = None
        self.chat.clear()
        self.chat.title.set_full("")
        self.composer.clear()
        self.composer.set_shelf([])
        self.chat.show_welcome(True, self._name())
        self.refresh_chats()
        self.window.show_chat()

    def open_chat(self, chat_id):
        if chat_id == self.chat_id:
            self.window.show_chat()
            return
        self.stop()
        self.stop_speaking()
        self.composer.set_pending([])
        self.chat_id = chat_id
        self._render()
        self.side.set_active(chat_id)
        self.window.show_chat()

    def _render(self):
        """Dibuja la conversación actual desde lo guardado."""
        self.chat.clear()
        chat = self.store.get_chat(self.chat_id)
        self.chat.title.set_full(chat["title"] if chat else "")
        messages = self.store.messages(self.chat_id)
        self.chat.show_welcome(not messages, self._name())
        previous = None
        for m in messages:
            if m["role"] == "user":
                self._draw_user(m)
                previous = m
                continue
            meta = m["meta"]
            w = self.chat.add_assistant(self.speak, self._retry_callback(previous))
            w.finish(m["content"], meta.get("notes", ()), meta.get("images", ()), meta.get("paths", ()), meta.get("error", False))
        self.composer.set_shelf(self.store.attachments(self.chat_id))
        self.chat.to_bottom()

    def _draw_user(self, m):
        self.chat.add_user(m["content"], m["meta"].get("files", ()), lambda: self.edit_message(m["id"]))

    def _retry_callback(self, user_message):
        return (lambda: self.retry(user_message["id"])) if user_message else None

    def rename_chat(self, chat_id, title):
        self.store.rename_chat(chat_id, title)
        if chat_id == self.chat_id:
            self.chat.title.set_full(title)
        self.refresh_chats()

    def delete_chat(self, chat_id):
        self.store.delete_chat(chat_id)
        if chat_id == self.chat_id:
            self.new_chat()
        self.refresh_chats()
        self.window.toast.show_message("Conversación eliminada.", "Deshacer",
                                       lambda: (self.store.restore_chat(chat_id), self.refresh_chats()), 7000)

    def export_chat(self, chat_id):
        chat = self.store.get_chat(chat_id)
        name = re.sub(r'[\\/:*?"<>|…]', "", chat["title"]).strip() or "conversacion"
        path, _ = QFileDialog.getSaveFileName(self.window, "Exportar conversación", f"{name}.md", "Markdown (*.md)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.store.export_markdown(chat_id))
                self.window.toast.show_message("Conversación exportada.")
            except OSError as e:
                self.window.toast.show_message(f"No pude guardar el archivo: {e}")

    def _drop_context(self, attachment_id):
        self.store.hide_attachment(attachment_id)
        self.composer.set_pending([a for a in self.composer.pending if a.get("id") != attachment_id])
        self.composer.set_shelf(self.store.attachments(self.chat_id))

    # ---------- enviar ----------
    def _ready(self) -> bool:
        backend = self.cfg.get("backend", "local")
        if backend != "local" and not self.api_keys.get(backend):
            self.window.toast.show_message(f"Falta tu API key de {BACKENDS[backend]}.", "Agregarla",
                                           lambda: self.window.show_settings("brain"))
            return False
        return self.worker is None

    def send(self, text, files):
        if not self._ready():
            return
        if self.chat_id is None:
            self.chat_id = self.store.create_chat(make_title(text or files[0]["filename"]))
            self.chat.title.set_full(self.store.get_chat(self.chat_id)["title"])
        # Los archivos nuevos quedan en el chat: cualquier modelo puede volver a usarlos después
        files = [f if f.get("id") else self.store.add_attachment(self.chat_id, f) for f in files]
        self.composer.clear()
        self._ask(text, files)

    def _ask(self, text, files):
        messages = self.store.messages(self.chat_id)
        shelf = self.store.attachments(self.chat_id)
        ctx = ctxlib.build(messages, self.store.get_chat(self.chat_id), self.store.facts(),
                           self.cfg.get("backend", "local") == "local")
        used = ctxlib.pick_files(text, files, shelf, ctx.last_files, ctx.recent_files)
        meta = {"files": [f["filename"] for f in files], "file_ids": [f["id"] for f in files],
                "used_ids": [f["id"] for f in used if f.get("id")]}
        mid = self.store.add_message(self.chat_id, "user", text, meta)
        self.chat.show_welcome(False)
        user = {"id": mid, "content": text, "meta": meta}
        self._draw_user(user)
        self._run(user, used, ctx)

    def _run(self, user, files, ctx):
        self._cancel_summary()
        self.stop_speaking()
        self.composer.set_busy(True)
        self.composer.set_shelf(self.store.attachments(self.chat_id))
        self._live = self.chat.add_assistant(self.speak, self._retry_callback(user))
        self.chat.to_bottom()
        self.refresh_chats()
        w = TurnWorker(user["content"], files, ctx, dict(self.cfg), self.api_keys, self.tool_executor)
        live, chat_id = self._live, self.chat_id
        w.delta.connect(lambda t: w is self.worker and live.add_text(t))
        w.reset.connect(lambda: w is self.worker and live.reset())
        w.progress.connect(lambda t: w is self.worker and live.set_status(t))
        w.finished_ok.connect(lambda r: self._on_reply(w, chat_id, r))
        w.failed.connect(lambda m: self._on_error(w, chat_id, m))
        w.finished.connect(lambda: self._forget(w))
        self.worker = w
        w.start()

    def _forget(self, worker):
        self._old = [o for o in self._old if o is not worker]

    def _end_turn(self):
        self.worker, live = None, self._live
        self._live = None
        self.chat.expire_cards()
        self.composer.set_busy(False)
        return live

    def _on_reply(self, worker, chat_id, r):
        if worker is not self.worker:
            return
        live = self._end_turn()
        meta = {"notes": r.notes + [f"🧠 {r.model}"], "trusted": r.trusted, "model": r.model, "role": r.role,
                "images": r.images, "paths": r.paths}
        self.store.add_message(chat_id, "assistant", r.text, meta)
        for path in r.images:
            try:
                self.store.add_attachment(chat_id, image_attachment(path))
            except OSError:
                pass
        live.finish(r.text, meta["notes"], r.images, r.paths)
        self.composer.set_shelf(self.store.attachments(chat_id))
        plain = strip_code_blocks(r.text)
        if (self.cfg.get("voice_enabled", True) and len(plain) <= self.cfg.get("auto_speak_max_chars", 400)
                and not self._quiet()):
            self.speak(r.text)
        QTimer.singleShot(1500, self._maybe_summarize)

    def _on_error(self, worker, chat_id, message):
        if worker is not self.worker:
            return
        live = self._end_turn()
        self.store.add_message(chat_id, "assistant", message, {"error": True})
        live.finish(message, error=True)

    def stop(self):
        """Corta la respuesta. Lo que ya se había escrito se queda en pantalla y en el contexto."""
        if self.worker is None:
            return
        worker = self.worker
        worker.cancelled = True
        self._old.append(worker)
        self.confirmation.cancel_all()
        live = self._end_turn()
        partial = live._raw.strip()
        notes = ["✋ Detenida por ti"]
        self.store.add_message(self.chat_id, "assistant", partial or "(Detenida antes de responder.)",
                               {"notes": notes, "error": not partial})
        live.finish(partial, notes)

    def _files_of(self, message):
        ids = message["meta"].get("used_ids", [])
        new = set(message["meta"].get("file_ids", []))
        return [f if f["id"] in new else dict(f, reused=True)
                for f in self.store.attachments(self.chat_id) if f["id"] in ids]

    def retry(self, user_id):
        """Vuelve a responder ese mensaje (quizá con otro modelo) con el contexto que había entonces."""
        if not self._ready():
            return
        messages = self.store.messages(self.chat_id)
        user = next((m for m in messages if m["id"] == user_id), None)
        if user is None:
            return
        self.store.delete_from(self.chat_id, user_id + 1)
        before = [m for m in messages if m["id"] < user_id]
        self._render()
        self._run(user, self._files_of(user), ctxlib.build(before, self.store.get_chat(self.chat_id), self.store.facts(),
                                                           self.cfg.get("backend", "local") == "local"))

    def edit_message(self, message_id):
        """Devuelve el mensaje al cuadro de texto y quita lo que venía después."""
        self.stop()
        m = next((m for m in self.store.messages(self.chat_id) if m["id"] == message_id), None)
        if m is None:
            return
        files = [f for f in self.store.attachments(self.chat_id) if f["id"] in m["meta"].get("file_ids", [])]
        self.store.delete_from(self.chat_id, message_id)
        self._render()
        self.composer.set_pending(files)
        self.composer.set_text(m["content"])

    # ---------- resumen de lo viejo ----------
    def _maybe_summarize(self):
        if self.worker or self.summarizer or self.chat_id is None or self.cfg.get("backend", "local") != "local":
            return
        chat = self.store.get_chat(self.chat_id)
        pending = ctxlib.pending_summary(self.store.messages(self.chat_id), chat)
        if not pending:
            return
        try:
            files = resolve_local_model(self.cfg, "general")[2]
        except ModelMissing:
            return
        w = SummaryWorker(self.chat_id, chat["summary"], *pending, files[0])
        w.done.connect(self.store.set_summary)
        w.finished.connect(lambda: self._summary_ended(w))
        self.summarizer = w
        w.start()

    def _summary_ended(self, worker):
        self._forget(worker)
        if self.summarizer is worker:
            self.summarizer = None

    def _cancel_summary(self):
        if self.summarizer is not None:
            self.summarizer.cancelled = True
            self._old.append(self.summarizer)
            self.summarizer = None

    # ---------- permisos ----------
    def _show_confirmation(self, request_id, title, detail):
        if self.worker is None:
            self.confirmation.answer(request_id, False)
            return
        if self._live:
            self._live.set_status("Esperando tu permiso…")
        self.window.show_chat()
        self.chat.add_confirmation(title, detail, lambda ok: self._answer(request_id, ok))
        QApplication.alert(self.window)

    def _answer(self, request_id, allowed):
        self.confirmation.answer(request_id, allowed)
        if self._live:
            self._live.set_status("Trabajando…")

    # ---------- voz ----------
    def _quiet(self) -> bool:
        if not self.cfg.get("quiet_hours_enabled", False):
            return False
        try:
            start, end = dtime.fromisoformat(self.cfg["quiet_start"]), dtime.fromisoformat(self.cfg["quiet_end"])
        except ValueError:
            return False
        now = datetime.now().time()
        return start <= now < end if start <= end else (now >= start or now < end)

    def _toggle_voice(self, on):
        self._quick(voice_enabled=on)
        if not on:
            self.stop_speaking()

    def speak(self, text):
        """Lee en voz alta; si ya está hablando, se calla."""
        if self._speaking:
            self.stop_speaking()
            return
        plain = re.sub(r"[*_#`>|]+|\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1) or "", strip_code_blocks(text)).strip()
        if not plain:
            return
        self._speaking = True
        w = SpeechWorker(self.voice, plain, self.cfg.get("voice_name"), self.cfg.get("voice_rate", "+0%"))
        w.audio_ready.connect(lambda data, ext: w is self._speech and self._speaking and self.player.play_bytes(data, ext))
        w.failed.connect(lambda m: w is self._speech and self._voice_ended(f"No pude hablar: {m}"))
        w.notice.connect(self._voice_notice)
        w.finished.connect(lambda: self._forget(w))
        self._speech = w
        self._old.append(w)
        w.start()

    def stop_speaking(self):
        if self._speaking:
            self._speaking, self._speech = False, None
            self.player.stop()

    def _voice_ended(self, error=""):
        self._speaking = False
        if error:
            self.window.toast.show_message(error)

    def _voice_notice(self, message):
        if not self._voice_warned:
            self._voice_warned = True
            self.window.toast.show_message(message)

    def toggle_mic(self):
        if self._transcriber is not None:
            return
        if not self._recording:
            self.stop_speaking()
            try:
                self.voice.start_recording()
            except Exception as e:
                self._mic_error(e)
                return
            self._recording = True
            self.composer.set_recording(True)
            return
        self._recording = False
        try:
            audio = self.voice.stop_recording()
        except Exception as e:
            self.composer.set_recording(False)
            self._mic_error(e)
            return
        self.composer.set_recording(False, busy=audio is not None)
        if audio is None:
            return
        t = TranscribeWorker(self.voice, audio)
        t.finished_ok.connect(self._on_transcribed)
        t.failed.connect(lambda m: self.window.toast.show_message(f"No pude transcribir: {m}"))
        t.finished.connect(self._mic_done)
        self._transcriber = t
        t.start()

    def _mic_error(self, e):
        text = str(e) if isinstance(e, NoMicrophone) else f"No pude usar el micrófono: {e}"
        self.window.toast.show_message(text, "Elegir micrófono", lambda: self.window.show_settings("voice"), 9000)

    def _mic_done(self):
        self._transcriber = None
        self.composer.set_recording(False)

    def _on_transcribed(self, text):
        """El dictado queda en el cuadro para que lo revises antes de enviarlo."""
        if text:
            before = self.composer.input.toPlainText().rstrip()
            self.composer.set_text(f"{before} {text}".strip())

    # ---------- ciclo de vida ----------
    def show(self):
        self.window.show()
        self.composer.input.setFocus()

    def shutdown(self):
        self.stop()
        self._cancel_summary()
        self.stop_speaking()
        self.settings.models.cancel()
        for w in list(self._old):
            w.wait(4000)
        ENGINE.unload_all()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS")
    app.setApplicationVersion("2.0.2")
    app.setDesktopFileName("jarvis")      # en Linux: icono y nombre correctos en la barra
    jarvis = JarvisApp()
    jarvis.show()
    app.aboutToQuit.connect(jarvis.shutdown)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
