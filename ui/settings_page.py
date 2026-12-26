"""Ajustes: secciones a la izquierda, cambios que se guardan solos."""
from PySide6.QtCore import Qt, QTime, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea,
                               QSpinBox, QStackedWidget, QTimeEdit, QVBoxLayout, QWidget)

from core.personality import DEFAULT_PERSONALITY
from core.router import BACKENDS
from settings_store import get_api_key, get_config, save_api_key, update_config
from ui.models_panel import DiagnosticsWorker, ModelsPanel
from ui.theme import ACCENTS
from ui.widgets import ElidedLabel, IconButton, button, label

VOICES = [
    ("Español (México) · Jorge", "es-MX-JorgeNeural"), ("Español (México) · Dalia", "es-MX-DaliaNeural"),
    ("Español (España) · Álvaro", "es-ES-AlvaroNeural"), ("Español (España) · Elvira", "es-ES-ElviraNeural"),
    ("Inglés (EE. UU.) · Guy", "en-US-GuyNeural"), ("Inglés (EE. UU.) · Aria", "en-US-AriaNeural"),
    ("Inglés (Reino Unido) · Ryan", "en-GB-RyanNeural"), ("Francés · Henri", "fr-FR-HenriNeural"),
    ("Italiano · Diego", "it-IT-DiegoNeural"), ("Alemán · Conrad", "de-DE-ConradNeural"),
    ("Portugués (Brasil) · Antonio", "pt-BR-AntonioNeural"), ("Japonés · Keita", "ja-JP-KeitaNeural"),
]
RATES = [("Lenta", "-25%"), ("Normal", "+0%"), ("Rápida", "+25%"), ("Muy rápida", "+50%")]
SECTIONS = [("general", "General"), ("brain", "Cerebro"), ("models", "Modelos"), ("voice", "Voz"),
            ("memory", "Memoria"), ("home", "Casa inteligente"), ("check", "Diagnóstico")]


class SettingsPage(QWidget):
    changed = Signal()
    closed = Signal()
    preview_voice = Signal()

    def __init__(self, store, web_tools, voice_manager):
        super().__init__()
        self.setObjectName("page")
        self.store, self.web_tools, self.voice = store, web_tools, voice_manager
        self._loading, self._diag = True, None
        self.fields = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 0)
        top = QHBoxLayout()
        top.addWidget(button("←  Volver al chat", "flat", self.closed.emit))
        top.addStretch()
        self.saved_label = label("", "small")
        top.addWidget(self.saved_label)
        outer.addLayout(top)

        body = QHBoxLayout()
        nav = QVBoxLayout()
        nav.setContentsMargins(12, 12, 12, 12)
        nav.setSpacing(2)
        nav.addWidget(label("Ajustes", "h2"))
        nav.addSpacing(8)
        self.pages = QStackedWidget()
        self.nav = {}
        for key, title in SECTIONS:
            b = button(title, "flat", lambda k=key: self.open(k))
            b.setCheckable(True)
            b.setMinimumWidth(170)
            nav.addWidget(b)
            self.nav[key] = b
            page, col = QWidget(), QVBoxLayout()
            page.setLayout(col)
            page.setMaximumWidth(720)
            col.setContentsMargins(20, 12, 24, 40)
            col.setSpacing(12)
            col.addWidget(label(title, "h1"))
            col.addSpacing(6)
            getattr(self, f"_build_{key}")(col)
            col.addStretch()
            host = QWidget()
            row = QHBoxLayout(host)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(page, 100)
            row.addStretch(1)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(host)
            self.pages.addWidget(scroll)
        nav.addStretch()
        body.addLayout(nav)
        body.addWidget(self.pages, 1)
        outer.addLayout(body, 1)
        self._saved_timer = QTimer(self)
        self._saved_timer.setSingleShot(True)
        self._saved_timer.timeout.connect(lambda: self.saved_label.setText(""))
        self.load()
        self.open("general")

    # ---------- piezas ----------
    def _field(self, col, title, widget, hint=""):
        row = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(title))
        if hint:
            text.addWidget(label(hint, "small", True))
        row.addLayout(text, 1)
        widget.setMinimumWidth(240)
        widget.setMaximumWidth(300)
        widget.setAccessibleName(title)
        row.addWidget(widget, 0, Qt.AlignVCenter)
        col.addLayout(row)
        return widget

    def _combo(self, col, key, title, options, hint=""):
        w = QComboBox()
        for text, value in options:
            w.addItem(text, value)
        w.activated.connect(lambda _: self.save(**{key: w.currentData()}))
        w.wheelEvent = lambda e: e.ignore()      # la rueda mueve la página, no cambia el ajuste
        self.fields[key] = w
        return self._field(col, title, w, hint)

    def _check(self, col, key, title, hint=""):
        w = QCheckBox(title)
        w.clicked.connect(lambda _=False: self.save(**{key: w.isChecked()}))
        self.fields[key] = w
        col.addWidget(w)
        if hint:
            h = label(hint, "small", True)
            h.setContentsMargins(28, 0, 0, 0)
            col.addWidget(h)
        return w

    def _line(self, col, key, title, hint="", secret=None):
        w = QLineEdit()
        if secret:
            w.setEchoMode(QLineEdit.Password)
            w.editingFinished.connect(lambda: self._save_secret(secret, w.text().strip()))
        else:
            w.editingFinished.connect(lambda: self.save(**{key: w.text().strip()}))
        self.fields[key] = w
        return self._field(col, title, w, hint)

    # ---------- secciones ----------
    def _build_general(self, col):
        self._line(col, "user_name", "¿Cómo te llamo?")
        self._combo(col, "appearance", "Apariencia", [("Oscura", "dark"), ("Clara", "light"), ("Como el sistema", "system")])
        self._combo(col, "theme", "Color de acento", [(v[0], k) for k, v in ACCENTS.items()])
        self._combo(col, "text_size", "Tamaño del texto",
                    [("Pequeño", 13), ("Normal", 14), ("Grande", 16), ("Muy grande", 18)])
        col.addSpacing(8)
        self._check(col, "web_search_enabled", "Permitir que JARVIS busque en internet",
                    "También puedes cambiarlo con el globo del cuadro de texto.")
        self._combo(col, "web_mode", "Cuándo buscar",
                    [("Siempre que pregunte algo", "always"), ("Solo si hace falta (más rápido)", "needed")],
                    "Sin conexión responde con su entrenamiento y te avisa. Tus archivos, código y temas personales no se buscan.")
        self._check(col, "label_sources", "Avisar cuando una respuesta sale de su entrenamiento y no de internet")
        col.addSpacing(8)
        col.addWidget(label("Personalidad", "h3"))
        col.addWidget(label("Cómo quieres que te hable. Se aplica a todos los modelos.", "small", True))
        self.personality = QPlainTextEdit()
        self.personality.setMinimumHeight(150)
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(700)
        self._typing.timeout.connect(lambda: self.save(personality_prompt=self.personality.toPlainText()))
        self.personality.textChanged.connect(lambda: None if self._loading else self._typing.start())
        col.addWidget(self.personality)
        col.addWidget(button("Restaurar la original", None, lambda: self.personality.setPlainText(DEFAULT_PERSONALITY)),
                      alignment=Qt.AlignLeft)

    def _build_brain(self, col):
        col.addWidget(label("Quién piensa las respuestas. Puedes cambiarlo a mitad de un chat sin perder el contexto.",
                            "muted", True))
        self._combo(col, "backend", "Cerebro", [("Local, dentro de JARVIS" if k == "local" else f"{v} (nube)", k)
                                                for k, v in BACKENDS.items()])
        self.fields["backend"].activated.connect(lambda _: self._show_backend())
        self.backend_boxes = {}
        for key in BACKENDS:
            box = QFrame()
            box.setObjectName("card")
            c = QVBoxLayout(box)
            c.setContentsMargins(16, 14, 16, 14)
            c.setSpacing(10)
            if key == "local":
                self._check(c, "auto_route", "Elegir el modelo según la tarea",
                            "Usa el de programación para código, el de visión para imágenes, etc.")
                self._check(c, "use_gpu", "Usar la GPU si está disponible")
                self._combo(c, "max_ctx", "Memoria de la conversación",
                            [("Corta (8 mil tokens)", 8192), ("Normal (16 mil)", 16384), ("Larga (32 mil)", 32768)],
                            "Más larga recuerda más, pero usa más RAM.")
            else:
                c.addWidget(label("Tus mensajes y archivos se envían a este servicio.", "small", True))
                self._line(c, f"key_{key}", "API key", "Se guarda en el almacén de contraseñas del sistema.", secret=key)
                self._line(c, f"{key}_model", "Modelo")
                if key == "ollama_cloud":
                    self._line(c, "ollama_cloud_vision_model", "Modelo para imágenes")
            self.backend_boxes[key] = box
            col.addWidget(box)

    def _build_models(self, col):
        col.addWidget(label("Cada tarea usa el modelo que mejor la resuelve, y todos comparten el contexto del chat.",
                            "muted", True))
        self.models = ModelsPanel()
        self.models.saved.connect(self.changed.emit)
        col.addWidget(self.models)

    def _build_voice(self, col):
        self._check(col, "voice_enabled", "Leer las respuestas en voz alta",
                    "También puedes cambiarlo con la bocina de arriba a la derecha del chat.")
        self._combo(col, "voice_name", "Voz", VOICES)
        self._combo(col, "voice_rate", "Velocidad", RATES)
        spin = QSpinBox()
        spin.setRange(50, 5000)
        spin.setSingleStep(50)
        spin.setSuffix(" caracteres")
        spin.editingFinished.connect(lambda: self.save(auto_speak_max_chars=spin.value()))
        self.fields["auto_speak_max_chars"] = spin
        self._field(col, "Leer solo respuestas de hasta", spin)
        col.addWidget(button("Probar la voz", None, self.preview_voice.emit), alignment=Qt.AlignLeft)
        col.addSpacing(8)
        self._combo(col, "mic_name", "Micrófono", [("El predeterminado del sistema", "")],
                    "Si conectas uno nuevo, vuelve a abrir esta sección.")
        self._check(col, "quiet_hours_enabled", "Horas silenciosas")
        for key, title in (("quiet_start", "Desde"), ("quiet_end", "Hasta")):
            t = QTimeEdit()
            t.setDisplayFormat("HH:mm")
            t.editingFinished.connect(lambda k=key, t=t: self.save(**{k: t.time().toString("HH:mm")}))
            self.fields[key] = t
            self._field(col, title, t)

    def _build_memory(self, col):
        col.addWidget(label("Datos que JARVIS tiene presentes en todos los chats, con cualquier modelo. "
                            "También puedes decirle «recuerda que…» u «olvida que…».", "muted", True))
        row = QHBoxLayout()
        self.fact_input = QLineEdit()
        self.fact_input.setPlaceholderText("Ej. Mi impresora 3D es una Ender 3")
        self.fact_input.returnPressed.connect(self._add_fact)
        row.addWidget(self.fact_input, 1)
        row.addWidget(button("Agregar", "primary", self._add_fact))
        col.addLayout(row)
        self.facts_col = QVBoxLayout()
        self.facts_col.setSpacing(2)
        col.addLayout(self.facts_col)

    def _build_home(self, col):
        col.addWidget(label("Conecta Home Assistant para controlar luces y dispositivos.", "muted", True))
        self._line(col, "home_assistant_url", "Dirección", "Ej. http://homeassistant.local:8123")
        self._line(col, "key_home_assistant", "Token de acceso", secret="home_assistant")

    def _build_check(self, col):
        col.addWidget(label("Revisa el motor, los modelos, internet, la voz y las librerías.", "muted", True))
        self.diag_btn = button("Revisar que todo funcione", "primary", self.run_diagnostics)
        col.addWidget(self.diag_btn, alignment=Qt.AlignLeft)
        self.diag_output = QPlainTextEdit()
        self.diag_output.setReadOnly(True)
        self.diag_output.setMinimumHeight(380)
        col.addWidget(self.diag_output)

    # ---------- datos ----------
    def load(self):
        self._loading = True
        cfg = get_config()
        for key, w in self.fields.items():
            if key.startswith("key_"):
                w.setText(get_api_key(key[4:]) or "")
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(cfg.get(key)))
            elif isinstance(w, QComboBox):
                i = w.findData(cfg.get(key))
                if i < 0:
                    w.addItem(str(cfg.get(key)), cfg.get(key))
                    i = w.count() - 1
                w.setCurrentIndex(i)
            elif isinstance(w, QSpinBox):
                w.setValue(cfg.get(key))
            elif isinstance(w, QTimeEdit):
                w.setTime(QTime.fromString(cfg.get(key), "HH:mm"))
            else:
                w.setText(str(cfg.get(key) or ""))
        if self.personality.toPlainText() != cfg["personality_prompt"]:
            self.personality.setPlainText(cfg["personality_prompt"])
        self._show_backend()
        self._draw_facts()
        self._loading = False

    def _notify(self, text):
        self.saved_label.setText(text)
        self._saved_timer.start(1800)

    def save(self, **changes):
        cfg = get_config()
        if self._loading or all(cfg.get(k) == v for k, v in changes.items()):
            return
        try:
            update_config(**changes)
        except Exception as e:
            self.saved_label.setText(f"No se pudo guardar: {e}")
            return
        self._notify("Guardado")
        self.changed.emit()

    def _save_secret(self, name, value):
        if value == (get_api_key(name) or ""):
            return
        try:
            save_api_key(name, value)
        except Exception as e:
            self.saved_label.setText(f"No se pudo guardar la clave: {e}")
            return
        self._notify("Guardado")
        self.changed.emit()

    def _show_backend(self):
        current = self.fields["backend"].currentData()
        for key, box in self.backend_boxes.items():
            box.setVisible(key == current)

    def _add_fact(self):
        text = self.fact_input.text().strip()
        if text:
            self.store.remember(text)
            self.fact_input.clear()
            self._draw_facts()

    def _draw_facts(self):
        while self.facts_col.count():
            w = self.facts_col.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        facts = self.store.facts()
        for f in facts:
            line = QFrame()
            line.setObjectName("row")
            row = QHBoxLayout(line)
            row.setContentsMargins(10, 4, 4, 4)
            row.addWidget(ElidedLabel(f["text"]), 1)
            row.addWidget(IconButton("close", "Olvidar", lambda i=f["id"]: (self.store.delete_fact(i), self._draw_facts()), 26, 16))
            self.facts_col.addWidget(line)
        if not facts:
            self.facts_col.addWidget(label("Todavía no hay nada guardado.", "small"))

    # ---------- navegación ----------
    def open(self, key):
        keys = [k for k, _ in SECTIONS]
        key = key if key in keys else "general"
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.pages.setCurrentIndex(keys.index(key))
        if key == "models":
            self.models.refresh()
        elif key == "memory":
            self._draw_facts()
        elif key == "voice":
            self._fill_mics()

    def _fill_mics(self):
        combo, saved = self.fields["mic_name"], get_config().get("mic_name", "")
        try:
            names = self.voice.microphones()
        except Exception:
            names = []
        combo.clear()
        combo.addItem("El predeterminado del sistema" if names else "No se detecta ningún micrófono", "")
        for n in names:
            combo.addItem(n, n)
        combo.setCurrentIndex(max(0, combo.findData(saved)))

    def run_diagnostics(self):
        if self._diag is not None:
            return
        self.diag_output.clear()
        self.diag_btn.setEnabled(False)
        self._diag = DiagnosticsWorker(get_config(), self.web_tools, self.voice)
        self._diag.line.connect(self.diag_output.appendPlainText)
        self._diag.finished.connect(self._diag_done)
        self._diag.start()

    def _diag_done(self):
        self._diag = None
        self.diag_btn.setEnabled(True)
