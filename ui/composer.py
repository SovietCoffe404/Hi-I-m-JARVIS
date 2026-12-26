"""El cuadro para escribir: texto que crece, archivos, internet, modelo, micrófono y enviar."""
import os
import tempfile
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QImage
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QMenu, QPlainTextEdit, QVBoxLayout, QWidget)

from ui.attachment_worker import AttachmentWorker
from ui.widgets import FileChip, IconButton, button, label, repolish

FILE_FILTER = (
    "Todos los archivos (*);;Imágenes (*.jpg *.jpeg *.png *.webp *.bmp);;Documentos (*.pdf *.docx *.txt *.md *.csv);;"
    "Código (*.py *.c *.cpp *.h *.ino *.js *.json);;Video (*.mp4 *.mov *.avi *.mkv *.webm);;STEP (*.step *.stp)"
)
MAX_FILES = 6


class _Input(QPlainTextEdit):
    submit = Signal()
    files = Signal(list)

    def __init__(self):
        super().__init__()
        self.setPlaceholderText("Escríbele a JARVIS…")
        self.setAccessibleName("Mensaje para JARVIS")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.setAcceptDrops(False)        # los archivos los recibe la ventana entera
        self.textChanged.connect(self.fit)
        self.fit()

    def fit(self):
        self.ensurePolished()
        line = self.fontMetrics().lineSpacing()
        lines = max(1, int(self.document().size().height()))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if lines > 9 else Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(min(lines, 9) * line + 18)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.fit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
            self.submit.emit()
            return
        super().keyPressEvent(event)

    def canInsertFromMimeData(self, source):
        return source.hasImage() or source.hasUrls() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        paths = [u.toLocalFile() for u in source.urls() if u.isLocalFile()]
        if paths:
            self.files.emit(paths)
        elif source.hasImage() and not source.hasText():
            image = QImage(source.imageData())
            path = os.path.join(tempfile.gettempdir(), time.strftime("captura_%H%M%S.png"))
            if image.save(path):
                self.files.emit([path])
        else:
            self.insertPlainText(source.text())


class Composer(QWidget):
    send = Signal(str, list)
    stop = Signal()
    mic = Signal()
    web_toggled = Signal(bool)
    model_chosen = Signal(str, str)      # backend, tarea forzada
    open_settings = Signal(str)
    drop_context = Signal(int)
    notice = Signal(str)

    def __init__(self):
        super().__init__()
        self.pending, self._workers = [], []
        self._busy = False
        self._cfg = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)

        # Archivos que JARVIS tiene presentes en este chat
        self.shelf = QWidget()
        self.shelf_row = QHBoxLayout(self.shelf)
        self.shelf_row.setContentsMargins(6, 0, 6, 0)
        self.shelf_row.setSpacing(6)
        self.shelf.hide()
        outer.addWidget(self.shelf)

        self.box = QFrame()
        self.box.setObjectName("composer")
        col = QVBoxLayout(self.box)
        col.setContentsMargins(12, 10, 10, 10)
        col.setSpacing(6)
        self.chips = QWidget()
        self.chips_row = QHBoxLayout(self.chips)
        self.chips_row.setContentsMargins(2, 0, 0, 0)
        self.chips_row.setSpacing(6)
        self.chips.hide()
        col.addWidget(self.chips)

        self.input = _Input()
        self.input.submit.connect(self.submit)
        self.input.files.connect(self.add_paths)
        self.input.textChanged.connect(self._refresh)
        self.input.installEventFilter(self)
        col.addWidget(self.input)

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(IconButton("plus", "Adjuntar archivos (también puedes arrastrarlos o pegarlos)", self.pick_files))
        self.web_btn = IconButton("globe", "Internet")
        self.web_btn.setCheckable(True)
        self.web_btn.clicked.connect(lambda _=False: self.web_toggled.emit(self.web_btn.isChecked()))
        row.addWidget(self.web_btn)
        row.addStretch()
        self.model_btn = button("Automático", "flat")
        self.model_btn.setToolTip("Qué modelo responde. El contexto se conserva aunque lo cambies.")
        self.model_menu = QMenu(self)
        self.model_menu.aboutToShow.connect(self._build_model_menu)
        self.model_btn.setMenu(self.model_menu)
        row.addWidget(self.model_btn)
        self.mic_btn = IconButton("mic", "Dictar", self.mic.emit)
        row.addWidget(self.mic_btn)
        self.send_btn = IconButton("up", "Enviar (Enter)", self._send_or_stop, 34, 20, "on_accent", "send")
        row.addWidget(self.send_btn)
        col.addLayout(row)
        outer.addWidget(self.box)
        self._refresh()

    def eventFilter(self, obj, event):
        if event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.box.setProperty("focused", event.type() == event.Type.FocusIn)
            repolish(self.box)
        return False

    # ---------- estado ----------
    def apply_config(self, cfg):
        from core.router import BACKENDS, cloud_model
        self._cfg = cfg
        on = cfg.get("web_search_enabled", True)
        self.web_btn.setChecked(on)
        self.web_btn.setToolTip("Internet encendido: busca cuando hace falta" if on else "Internet apagado: responde sin buscar")
        self.web_btn.refresh()
        if cfg.get("backend", "local") == "local":
            text = {"general": "Chat", "code": "Programación", "documents": "Documentos"}.get(cfg.get("force_role"), "Automático")
        else:
            text = f"{BACKENDS[cfg['backend']]} · {cloud_model(cfg, False)}"
        self.model_btn.setText(text + "  ▾")

    def _build_model_menu(self):
        from core.router import BACKENDS
        m = self.model_menu
        m.clear()
        group = QActionGroup(m)
        backend, forced = self._cfg.get("backend", "local"), self._cfg.get("force_role", "")
        roles = self._cfg.get("roles", {})

        def add(text, b, r):
            a = QAction(text, m, checkable=True)
            a.setChecked(backend == b and (b != "local" or forced == r))
            a.triggered.connect(lambda _=False: self.model_chosen.emit(b, r))
            group.addAction(a)
            m.addAction(a)
        add("Automático, según la tarea", "local", "")
        for key, name in (("general", "Chat"), ("code", "Programación"), ("documents", "Documentos")):
            add(f"{name}  ({roles.get(key, '')})", "local", key)
        m.addSeparator()
        for key in ("ollama_cloud", "claude", "openai"):
            add(f"{BACKENDS[key]} (nube)", key, "")
        m.addSeparator()
        m.addAction("Administrar modelos…", lambda: self.open_settings.emit("models"))

    def set_busy(self, busy):
        self._busy = busy
        self.send_btn.set_icon("stop" if busy else "up", "Detener (Esc)" if busy else "Enviar (Enter)")
        self._refresh()

    def set_recording(self, on, busy=False):
        self.mic_btn.set_icon("stop" if on else "mic", "Terminar de dictar" if on else "Dictar",
                              "danger" if on else "muted")
        self.mic_btn.setEnabled(not busy)
        self.input.setPlaceholderText("Te escucho…" if on else "Transcribiendo…" if busy else "Escríbele a JARVIS…")

    def _refresh(self):
        ready = bool(self.input.toPlainText().strip() or self.pending) and not self._workers
        self.send_btn.setEnabled(self._busy or ready)
        self.send_btn.color = "on_accent" if self.send_btn.isEnabled() else "faint"
        self.send_btn.refresh()

    def set_drop(self, on):
        self.box.setProperty("drop", on)
        repolish(self.box)

    # ---------- archivos ----------
    def pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Adjuntar archivos", "", FILE_FILTER)
        self.add_paths(paths)

    def add_paths(self, paths):
        for path in paths:
            if len(self.pending) + len(self._workers) >= MAX_FILES:
                self.notice.emit(f"Puedes adjuntar hasta {MAX_FILES} archivos por mensaje.")
                break
            if os.path.isdir(path):
                self.notice.emit("Adjunta archivos, no carpetas.")
                continue
            w = AttachmentWorker(path)
            w.finished_ok.connect(self._file_ready)
            w.failed.connect(self.notice.emit)
            w.finished.connect(lambda w=w: self._file_done(w))
            self._workers.append(w)
            w.start()
        self._draw_chips()

    def _file_ready(self, att):
        self.pending.append(att)
        self._draw_chips()
        self.input.setFocus()

    def _file_done(self, worker):
        self._workers = [w for w in self._workers if w is not worker]
        self._draw_chips()

    def _remove(self, att):
        self.pending = [a for a in self.pending if a is not att]
        self._draw_chips()

    def set_pending(self, files):
        self.pending = list(files)
        self._draw_chips()

    @staticmethod
    def _clear(row):
        while row.count():
            item = row.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def _draw_chips(self):
        self._clear(self.chips_row)
        for a in self.pending:
            self.chips_row.addWidget(FileChip(a["kind"], a.get("preview_text", a["filename"]), None,
                                              lambda a=a: self._remove(a), a["filename"]))
        if self._workers:
            self.chips_row.addWidget(label("Leyendo archivo…", "small"))
        self.chips_row.addStretch()
        self.chips.setVisible(bool(self.pending or self._workers))
        self._refresh()

    def set_shelf(self, attachments):
        """Archivos que ya están en la conversación: clic para usarlos otra vez, ✕ para que los olvide."""
        self._clear(self.shelf_row)
        self.shelf.setVisible(bool(attachments))
        if not attachments:
            return
        self.shelf_row.addWidget(label("En contexto", "small"))
        for a in attachments[-3:]:
            self.shelf_row.addWidget(FileChip(
                a["kind"], a["filename"], lambda a=a: self._reuse(a), lambda a=a: self.drop_context.emit(a["id"]),
                "Clic para usarlo en el siguiente mensaje. La ✕ hace que JARVIS lo olvide."))
        if len(attachments) > 3:
            self.shelf_row.addWidget(label(f"y {len(attachments) - 3} más", "small"))
        self.shelf_row.addStretch()

    def _reuse(self, att):
        if all(p.get("id") != att["id"] for p in self.pending):
            self.pending.append(att)
            self._draw_chips()
        self.input.setFocus()

    # ---------- envío ----------
    def _send_or_stop(self):
        self.stop.emit() if self._busy else self.submit()

    def submit(self):
        if self._busy or self._workers:
            return
        text, files = self.input.toPlainText().strip(), self.pending
        if not text and not files:
            return
        self.send.emit(text, files)

    def clear(self):
        self.input.clear()
        self.set_pending([])

    def set_text(self, text):
        self.input.setPlainText(text)
        self.input.moveCursor(self.input.textCursor().MoveOperation.End)
        self.input.setFocus()
