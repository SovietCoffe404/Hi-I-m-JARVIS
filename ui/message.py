"""Mensajes del chat: los tuyos en burbuja, los de JARVIS a todo el ancho."""
import os
import subprocess

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.jarvis_orb import JarvisOrb
from ui.markdown_view import MessageBody
from ui.widgets import FileChip, IconButton, button, label


def show_in_folder(path: str):
    if not os.path.exists(path):
        return
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


class _HoverActions(QWidget):
    """Botones que ocupan siempre su lugar pero solo se ven al pasar el cursor (o al llegar con Tab)."""

    def __init__(self, owner, always=False):
        super().__init__()
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(2)
        self.setFixedHeight(28)
        self.always = always
        self.buttons = []
        owner.installEventFilter(self)

    def add(self, name, tip, callback):
        b = IconButton(name, tip, callback, 28, 16)
        self.buttons.append(b)
        self.row.addWidget(b)
        b.setVisible(self.always)
        return b

    def eventFilter(self, obj, event):
        if not self.always and event.type() in (QEvent.Enter, QEvent.Leave):
            for b in self.buttons:
                b.setVisible(event.type() == QEvent.Enter)
        return False


class UserMessage(QWidget):
    def __init__(self, text, files=(), on_edit=None):
        super().__init__()
        self.text = text
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        if files:
            chips = QHBoxLayout()
            chips.setSpacing(6)
            chips.addStretch()
            for f in files[-4:]:
                ext = f.rsplit(".", 1)[-1].lower()
                kind = "image" if ext in ("png", "jpg", "jpeg", "webp", "bmp") else \
                    "video" if ext in ("mp4", "mov", "avi", "mkv", "webm") else "file"
                chips.addWidget(FileChip(kind, f))
            col.addLayout(chips)
        self.lbl = None
        if text:
            self.bubble = QFrame()
            self.bubble.setObjectName("bubble")
            inner = QHBoxLayout(self.bubble)
            inner.setContentsMargins(16, 10, 16, 10)
            self.lbl = label(text, wrap=True)
            self.lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            inner.addWidget(self.lbl)
        self.actions = _HoverActions(self)
        if text:
            self.copy_btn = self.actions.add("copy", "Copiar", self._copy)
        if on_edit:
            self.actions.add("edit", "Editar y volver a enviar", on_edit)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.actions, 0, Qt.AlignVCenter)
        if text:
            row.addWidget(self.bubble)
        col.addLayout(row)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.text)
        self.copy_btn.flash()

    def _fit(self):
        if self.lbl is None:
            return
        self.lbl.ensurePolished()
        limit = max(160, int(self.width() * 0.8) - 32)
        fm = self.lbl.fontMetrics()
        need = max(fm.horizontalAdvance(line) for line in (self.text.split("\n") or [""])) + 4
        width = min(need, limit)
        self.lbl.setFixedWidth(width)
        self.lbl.setFixedHeight(self.lbl.heightForWidth(width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()


class AssistantMessage(QWidget):
    """Una respuesta. Empieza como «Pensando…», se escribe en vivo y termina con sus notas y botones."""

    def __init__(self, on_speak=None, on_retry=None):
        super().__init__()
        self.on_speak, self.on_retry = on_speak, on_retry
        self._raw, self._shown = "", None
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(8)

        self.status_row = QWidget()
        s = QHBoxLayout(self.status_row)
        s.setContentsMargins(0, 0, 0, 0)
        self.orb = JarvisOrb(34)
        self.orb.set_state("thinking")
        self.status = label("Pensando…", "muted")
        s.addWidget(self.orb)
        s.addWidget(self.status)
        s.addStretch()
        self.col.addWidget(self.status_row)

        self.body = MessageBody()
        self.col.addWidget(self.body)
        self.extra = QVBoxLayout()
        self.extra.setSpacing(8)
        self.col.addLayout(self.extra)

        self._timer = QTimer(self)      # agrupa el texto: repinta como máximo ~16 veces por segundo
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._paint)

    # ---------- en vivo ----------
    def set_status(self, text):
        self.status.setText(text)

    def add_text(self, delta):
        self._raw += delta
        if not self._timer.isActive():
            self._timer.start()

    def reset(self):
        self._raw = ""
        self._timer.stop()
        self._paint()

    def _paint(self):
        if self._raw == self._shown:
            self._timer.stop()
            return
        self._shown = self._raw
        self.status_row.setVisible(not self._raw.strip())
        self.body.set_text(self._raw)

    # ---------- terminado ----------
    def finish(self, text, notes=(), images=(), paths=(), error=False):
        self._timer.stop()
        self._raw = text
        self._paint()
        self.status_row.hide()
        self.text = text
        for path in images:
            self._add_image(path)
        existing = [p for p in paths if os.path.exists(p)]
        if existing:
            row = QHBoxLayout()
            for p in existing[:3]:
                row.addWidget(FileChip("file", os.path.basename(p), lambda p=p: show_in_folder(p),
                                       tip=f"{p}\nClic para verlo en su carpeta"))
            row.addStretch()
            self.extra.addLayout(row)
        self._add_footer(list(notes), error)

    def _add_image(self, path):
        pm = QPixmap(path)
        if pm.isNull():
            return
        pic = QLabel()
        pic.setPixmap(pm.scaled(420, 420, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        pic.setToolTip(f"{path}\nClic para abrirla")
        pic.setCursor(Qt.PointingHandCursor)
        pic.mouseReleaseEvent = lambda e: QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.extra.addWidget(pic, alignment=Qt.AlignLeft)

    def _add_footer(self, notes, error):
        actions = _HoverActions(self, always=True)
        if not error:
            self.copy_btn = actions.add("copy", "Copiar respuesta", self._copy)
            if self.on_speak:
                actions.add("speaker", "Leer en voz alta (otro clic la detiene)", lambda: self.on_speak(self.text))
        if self.on_retry:
            actions.add("retry", "Volver a intentar", self.on_retry)
        # Los avisos siempre se ven; el resto se resume en una línea y se abre con un clic
        warnings = [n for n in notes if n.startswith(("⚠", "✋", "✂"))]
        for n in warnings:
            self.extra.addWidget(label(n, "small", wrap=True))
        rest = [n for n in notes if n not in warnings]
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(actions)
        if rest:
            self.details = label("\n".join(rest), "small", wrap=True)
            self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.details.hide()
            heads = [n for n in rest if not n.startswith("   ")]
            text = heads[0] + (f"  ·  +{len(rest) - 1}" if len(rest) > 1 else "")
            toggle = button(text if len(text) < 90 else text[:88] + "…", "note")
            toggle.setToolTip("Ver el detalle de esta respuesta")
            toggle.clicked.connect(lambda _=False: self.details.setVisible(not self.details.isVisible()))
            row.addWidget(toggle)
        row.addStretch()
        self.extra.addLayout(row)
        if rest:
            self.extra.addWidget(self.details)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.text)
        self.copy_btn.flash()


class ConfirmCard(QFrame):
    """Permiso dentro del chat para una acción riesgosa."""

    def __init__(self, title, detail, on_answer):
        super().__init__()
        self.setObjectName("ask")
        self._done = False
        self._on_answer = on_answer
        col = QVBoxLayout(self)
        col.setContentsMargins(16, 14, 16, 12)
        col.setSpacing(10)
        col.addWidget(label(title, "h3", wrap=True))
        from ui.markdown_view import CodeBlock
        self.detail = CodeBlock(detail, "texto")
        self.detail.MAX_LINES = 14
        self.detail._fit()
        col.addWidget(self.detail)
        row = QHBoxLayout()
        self.deny = button("Cancelar", None, lambda: self._answer(False))
        self.allow = button("Permitir", "primary", lambda: self._answer(True))
        row.addStretch()
        row.addWidget(self.deny)
        row.addWidget(self.allow)
        col.addLayout(row)

    def _answer(self, allowed):
        """Al responder, la tarjeta se quita: lo que pasó queda anotado bajo la respuesta."""
        if self._done:
            return
        self._done = True
        self.hide()
        self._on_answer(allowed)

    def expire(self):
        self._done = True
        self.hide()
