"""Piezas pequeñas que se repiten en toda la interfaz."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton

from ui.icons import icon, pixmap
from ui.theme import THEME


def label(text="", name=None, wrap=False) -> QLabel:
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, name=None, on_click=None) -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    if on_click:
        b.clicked.connect(lambda _=False: on_click())
    return b


def separator() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    return f


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class IconButton(QToolButton):
    def __init__(self, name, tip, on_click=None, size=34, icon_size=20, color="muted", obj=None):
        super().__init__()
        self.name, self.color, self.icon_size = name, color, icon_size
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFixedSize(size, size)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setCursor(Qt.PointingHandCursor)
        if obj:
            self.setObjectName(obj)
        if on_click:
            self.clicked.connect(lambda _=False: on_click())
        self.toggled.connect(lambda _: self.refresh())
        THEME.changed.connect(self.refresh)
        self.refresh()

    def set_icon(self, name, tip=None, color=None):
        self.name = name
        self.color = color or self.color
        if tip:
            self.setToolTip(tip)
            self.setAccessibleName(tip)
        self.refresh()

    def refresh(self):
        self.setIcon(icon(self.name, THEME["accent" if self.isChecked() else self.color], self.icon_size))

    def flash(self, name="check"):
        """Confirma la acción cambiando el icono un momento."""
        old = self.name
        self.set_icon(name)
        QTimer.singleShot(1200, self, lambda: self.set_icon(old))


class IconLabel(QLabel):
    def __init__(self, name, size=18, color="muted"):
        super().__init__()
        self.name, self.size_, self.color = name, size, color
        self.setFixedSize(size, size)
        THEME.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.setPixmap(pixmap(self.name, THEME[self.color], self.size_))


class ElidedLabel(QLabel):
    """Etiqueta de una línea que se recorta con «…» según el ancho disponible."""

    def __init__(self, text="", name=None):
        super().__init__()
        self._full = text
        if name:
            self.setObjectName(name)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setToolTip(text)
        super().setText(text)

    def full(self):
        return self._full

    def set_full(self, text):
        self._full = text
        self.setToolTip(text)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(0, self.width() - 2)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


class FileChip(QFrame):
    """Un archivo: en el cuadro de texto, en un mensaje o en el contexto del chat."""
    ICONS = {"image": "image", "video": "video"}

    def __init__(self, kind, text, on_click=None, on_remove=None, tip=""):
        super().__init__()
        self.setObjectName("file")
        self._on_click = on_click
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 5, 6 if on_remove else 10, 5)
        row.setSpacing(7)
        row.addWidget(IconLabel(self.ICONS.get(kind, "file"), 16))
        text = text if len(text) <= 38 else text[:22] + "…" + text[-14:]
        row.addWidget(label(text, "small"))
        if on_remove:
            row.addWidget(IconButton("close", "Quitar", on_remove, 22, 14))
        if on_click:
            self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def mouseReleaseEvent(self, event):
        if self._on_click and event.button() == Qt.LeftButton:
            self._on_click()


class Toast(QFrame):
    """Aviso breve abajo de la ventana, con una acción opcional (p. ej. «Deshacer»)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        self.text = label("")
        self.action = button("", "flat")
        self.action.clicked.connect(self._act)
        self._callback = None
        row.addWidget(self.text)
        row.addWidget(self.action)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text, action="", callback=None, ms=4500):
        self.text.setWordWrap(len(text) > 80)
        self.text.setMinimumWidth(460 if len(text) > 80 else 0)
        self.text.setText(text)
        self._callback = callback
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.timer.start(ms + max(0, len(text) - 60) * 40)

    def _act(self):
        self.hide()
        if self._callback:
            self._callback()

    def place(self):
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 24)
