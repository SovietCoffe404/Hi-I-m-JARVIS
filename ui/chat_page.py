"""La conversación: columna centrada, bienvenida cuando está vacía y cuadro de texto abajo."""
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QProgressBar, QScrollArea, QVBoxLayout, QWidget)

from ui.composer import Composer
from ui.jarvis_orb import JarvisOrb
from ui.message import AssistantMessage, ConfirmCard, UserMessage
from ui.widgets import ElidedLabel, IconButton, button, label

COLUMN = 780
SUGGESTIONS = [
    ("Resume un documento", "Resume este documento en 5 puntos:", True),
    ("Explícame una imagen", "¿Qué ves en esta imagen?", True),
    ("Ayúdame con código", "Escribe un script en Python que ", False),
    ("Busca algo actual", "Busca en internet las noticias de hoy sobre ", False),
]


def centered(widget) -> QWidget:
    """Columna de ancho cómodo para leer, centrada en la ventana."""
    host = QWidget()
    row = QHBoxLayout(host)
    row.setContentsMargins(20, 0, 20, 0)
    row.addStretch(1)
    widget.setMaximumWidth(COLUMN)
    row.addWidget(widget, 100)
    row.addStretch(1)
    return host


def greeting(name="") -> str:
    h = datetime.now().hour
    text = "Buenos días" if 5 <= h < 12 else "Buenas tardes" if 12 <= h < 19 else "Buenas noches"
    return f"{text}, {name}" if name else text


class SetupCard(QFrame):
    """Primer arranque: un solo botón para dejar los modelos listos."""
    start = Signal()
    cancel = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 16, 18, 16)
        col.setSpacing(10)
        self.title = label("Falta preparar los modelos", "h3")
        self.text = label("", "muted", wrap=True)
        self.bar = QProgressBar()
        self.bar.hide()
        self.btn = button("Descargar lo recomendado", "primary", self.start.emit)
        self.stop_btn = button("Cancelar", None, self.cancel.emit)
        self.stop_btn.hide()
        row = QHBoxLayout()
        row.addWidget(self.btn)
        row.addWidget(self.stop_btn)
        row.addStretch()
        for w in (self.title, self.text, self.bar):
            col.addWidget(w)
        col.addLayout(row)

    def set_progress(self, text, fraction):
        self.btn.hide()
        self.stop_btn.show()
        self.bar.show()
        self.text.setText(text)
        self.bar.setRange(0, 0 if fraction < 0 else 1000)
        if fraction >= 0:
            self.bar.setValue(int(fraction * 1000))

    def set_idle(self, text):
        self.text.setText(text)
        self.bar.hide()
        self.stop_btn.hide()
        self.btn.show()


class ChatPage(QWidget):
    sidebar_requested = Signal()
    speak_toggled = Signal(bool)
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self._stick = True
        self.cards = []
        self.live = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 16)
        col.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(12, 10, 12, 6)
        self.side_btn = IconButton("sidebar", "Mostrar barra lateral (Ctrl+B)", self.sidebar_requested.emit)
        self.title = ElidedLabel("", "muted")
        self.speak_btn = IconButton("mute", "Lectura en voz alta")
        self.speak_btn.setCheckable(True)
        self.speak_btn.clicked.connect(lambda _=False: self.speak_toggled.emit(self.speak_btn.isChecked()))
        top.addWidget(self.side_btn)
        top.addWidget(self.title, 1)
        top.addWidget(self.speak_btn)
        col.addLayout(top)

        self.top_space = QWidget()
        col.addWidget(self.top_space, 1)

        # --- mensajes ---
        self.column = QWidget()
        self.column.setObjectName("column")
        self.msgs = QVBoxLayout(self.column)
        self.msgs.setContentsMargins(0, 10, 0, 24)
        self.msgs.setSpacing(18)
        self.msgs.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = centered(self.column)
        host.layout().setContentsMargins(30, 0, 20, 0)      # compensa la barra: alineado con el cuadro de texto
        self.scroll.setWidget(host)
        bar = self.scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._on_range)
        bar.valueChanged.connect(self._on_scroll)
        col.addWidget(self.scroll, 100)
        self.bottom_btn = IconButton("down", "Ir al final", self.to_bottom, obj="round")
        self.bottom_btn.setParent(self.scroll)
        self.bottom_btn.hide()

        # --- bienvenida ---
        self.welcome = QWidget()
        w = QVBoxLayout(self.welcome)
        w.setContentsMargins(0, 0, 0, 22)
        w.setSpacing(14)
        self.orb = JarvisOrb(130)
        w.addWidget(self.orb, alignment=Qt.AlignHCenter)
        self.hello = label("", "h1")
        self.hello.setAlignment(Qt.AlignCenter)
        w.addWidget(self.hello)
        self.setup = SetupCard()
        self.setup.hide()
        w.addWidget(self.setup)
        col.addWidget(centered(self.welcome))

        self.composer = Composer()
        col.addWidget(centered(self.composer))

        # --- ideas para empezar ---
        self.ideas = QWidget()
        grid = QGridLayout(self.ideas)
        grid.setContentsMargins(0, 14, 0, 0)
        grid.setSpacing(8)
        for i, (text, prompt, files) in enumerate(SUGGESTIONS):
            b = button(text, "suggest")
            b.clicked.connect(lambda _=False, p=prompt, f=files: self._suggest(p, f))
            grid.addWidget(b, i // 2, i % 2)
        self.ideas_host = centered(self.ideas)
        col.addWidget(self.ideas_host)
        self.bottom_space = QWidget()
        col.addWidget(self.bottom_space, 1)
        self.setAcceptDrops(True)
        self.show_welcome(True)

    # ---------- arrastrar archivos ----------
    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.composer.set_drop(True)

    def dragLeaveEvent(self, event):
        self.composer.set_drop(False)

    def dropEvent(self, event):
        self.composer.set_drop(False)
        self.files_dropped.emit([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    # ---------- bienvenida ----------
    def show_welcome(self, on, name=""):
        self.hello.setText(greeting(name))
        self.scroll.setVisible(not on)
        for w in (self.welcome.parentWidget(), self.ideas_host, self.top_space, self.bottom_space):
            w.setVisible(on)

    def _suggest(self, prompt, files):
        self.composer.set_text(prompt)
        if files:
            self.composer.pick_files()

    # ---------- mensajes ----------
    def _add(self, widget):
        self.msgs.insertWidget(self.msgs.count() - 1, widget)
        return widget

    def add_user(self, text, files=(), on_edit=None):
        self._stick = True
        return self._add(UserMessage(text, files, on_edit))

    def add_assistant(self, on_speak=None, on_retry=None):
        return self._add(AssistantMessage(on_speak, on_retry))

    def add_confirmation(self, title, detail, on_answer):
        card = ConfirmCard(title, detail, on_answer)
        self.cards.append(card)
        self._stick = True
        self._add(card)
        self.to_bottom()
        card.allow.setFocus()

    def expire_cards(self):
        for c in self.cards:
            c.expire()
        self.cards.clear()

    def clear(self):
        self.cards.clear()
        while self.msgs.count() > 1:
            w = self.msgs.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def remove(self, widget):
        self.msgs.removeWidget(widget)
        widget.hide()
        widget.deleteLater()

    # ---------- desplazamiento ----------
    def _on_range(self, _min, maximum):
        if self._stick:
            self.scroll.verticalScrollBar().setValue(maximum)
        self._place_bottom_btn()

    def _on_scroll(self, value):
        self._stick = value >= self.scroll.verticalScrollBar().maximum() - 60
        self._place_bottom_btn()

    def to_bottom(self):
        self._stick = True
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        QTimer.singleShot(60, self, lambda: bar.setValue(bar.maximum()))

    def _place_bottom_btn(self):
        self.bottom_btn.move((self.scroll.width() - self.bottom_btn.width()) // 2, self.scroll.height() - 46)
        self.bottom_btn.setVisible(not self._stick and self.scroll.isVisible())
        self.bottom_btn.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_bottom_btn()

    def set_speak(self, on):
        self.speak_btn.setChecked(on)
        self.speak_btn.set_icon("speaker" if on else "mute",
                                "Lee las respuestas en voz alta (clic para silenciar)" if on else "Voz silenciada (clic para activar)")
