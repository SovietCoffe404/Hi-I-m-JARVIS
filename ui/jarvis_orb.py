"""El orbe de JARVIS: late en reposo y cambia de ritmo al pensar, escuchar o hablar."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ui.theme import THEME


class JarvisOrb(QWidget):
    def __init__(self, size=96, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._state = "idle"
        self._pulse = 0.0
        self._growing = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        THEME.changed.connect(self.update)

    def showEvent(self, event):
        self._timer.start(33)

    def hideEvent(self, event):
        self._timer.stop()

    def set_state(self, state: str):
        self._state = state

    def _tick(self):
        speed = {"idle": 0.01, "listening": 0.04, "thinking": 0.02, "speaking": 0.05}.get(self._state, 0.01)
        if self._growing:
            self._pulse += speed
            if self._pulse >= 1.0:
                self._pulse = 1.0
                self._growing = False
        else:
            self._pulse -= speed
            if self._pulse <= 0.0:
                self._pulse = 0.0
                self._growing = True
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        base_radius = min(w, h) / 4.2
        pulse_radius = base_radius + (self._pulse * base_radius * 0.25)

        color = QColor(THEME["warn"] if self._state == "thinking" else THEME["accent"])

        glow = QRadialGradient(cx, cy, pulse_radius * 1.6)
        glow_color = QColor(color)
        glow_color.setAlpha(90)
        glow.setColorAt(0.0, glow_color)
        transparent = QColor(color)
        transparent.setAlpha(0)
        glow.setColorAt(1.0, transparent)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(cx - pulse_radius * 1.6, cy - pulse_radius * 1.6, pulse_radius * 3.2, pulse_radius * 3.2)

        painter.setBrush(Qt.NoBrush)
        pen = QPen(color, 2)
        painter.setPen(pen)
        painter.drawEllipse(cx - pulse_radius, cy - pulse_radius, pulse_radius * 2, pulse_radius * 2)

        inner_color = QColor(color)
        inner_color.setAlpha(60)
        painter.setBrush(inner_color)
        painter.setPen(Qt.NoPen)
        inner_radius = base_radius * 0.6
        painter.drawEllipse(cx - inner_radius, cy - inner_radius, inner_radius * 2, inner_radius * 2)
