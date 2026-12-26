"""Colores, tamaños y hoja de estilos. Un solo lugar para cambiar cómo se ve JARVIS."""
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication

BASES = {
    "dark": {"bg": "#17191c", "side": "#121416", "panel": "#1f2226", "raised": "#282c31", "border": "#30353b",
             "text": "#e9ebee", "muted": "#9aa1aa", "faint": "#6d747d", "code": "#101214", "danger": "#ff7b72",
             "warn": "#f0b45a", "ok": "#5fcf8a", "scroll": "#3a4047"},
    "light": {"bg": "#fbfbfa", "side": "#f2f3f3", "panel": "#ffffff", "raised": "#e3e7ea", "border": "#dcdfe2",
              "text": "#1d2125", "muted": "#5d656e", "faint": "#858d96", "code": "#f4f5f6", "danger": "#c62f26",
              "warn": "#96600a", "ok": "#1c7f47", "scroll": "#c6cbd0"},
}
# acento: (oscuro, claro)
ACCENTS = {
    "cyan": ("Cian", "#45c4e6", "#0b7f9f"),
    "green": ("Verde", "#55d17a", "#1b7f41"),
    "red": ("Rojo", "#ff7a70", "#c0362c"),
    "purple": ("Púrpura", "#b58cff", "#7040c8"),
    "amber": ("Ámbar", "#f2b04c", "#96600a"),
}
FONT = '"Segoe UI Variable Text", "Segoe UI", "Ubuntu", "Inter", "Noto Sans", sans-serif'
MONO = '"Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace'


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.size = 14
        self.dark = True
        self._build("dark", "cyan")

    def _build(self, base, accent):
        self.dark = base == "dark"
        _, on_dark, on_light = ACCENTS.get(accent, ACCENTS["cyan"])
        self.c = {**BASES[base], "accent": on_dark if self.dark else on_light,
                  "on_accent": "#0d1113" if self.dark else "#ffffff"}
        a = QColor(self.c["accent"])
        self.c["tint"] = f"rgba({a.red()},{a.green()},{a.blue()},{0.14 if self.dark else 0.10})"

    def apply(self, appearance: str, accent: str, size: int):
        if appearance == "system":
            app = QGuiApplication.instance()
            light = app is not None and app.styleHints().colorScheme() == Qt.ColorScheme.Light
            appearance = "light" if light else "dark"
        self._build("light" if appearance == "light" else "dark", accent)
        self.size = max(12, min(20, int(size or 14)))
        self.changed.emit()

    def __getitem__(self, key):
        return self.c[key]


THEME = Theme()


def stylesheet() -> str:
    c, s = THEME.c, THEME.size
    return f"""
* {{ font-family: {FONT}; font-size: {s}px; color: {c['text']}; }}
QMainWindow, QWidget#page, QWidget#column, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['bg']}; border: none; }}
QWidget#sidebar, QWidget#sidebar QScrollArea, QWidget#sidebar QScrollArea > QWidget > QWidget {{ background: {c['side']}; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {c['muted']}; }}
QLabel#small {{ color: {c['muted']}; font-size: {s - 2}px; }}
QLabel#group {{ color: {c['faint']}; font-size: {s - 2}px; font-weight: 600; padding: 12px 10px 4px 7px; }}
QLabel#h1 {{ font-size: {s + 12}px; font-weight: 600; }}
QLabel#h2 {{ font-size: {s + 4}px; font-weight: 600; }}
QLabel#h3 {{ font-weight: 600; }}
QToolTip {{ background: {c['raised']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px 6px; }}

QPushButton {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {c['raised']}; }}
QPushButton:focus {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['faint']}; }}
QPushButton#primary {{ background: {c['accent']}; color: {c['on_accent']}; border: 1px solid {c['accent']}; font-weight: 600; }}
QPushButton#primary:hover {{ border-color: {c['text']}; }}
QPushButton#primary:disabled {{ background: {c['raised']}; color: {c['faint']}; border-color: {c['border']}; }}
QPushButton#danger {{ color: {c['danger']}; }}
QPushButton#flat {{ background: transparent; border: 1px solid transparent; padding: 5px 8px; text-align: left; }}
QPushButton#flat:hover {{ background: {c['raised']}; }}
QPushButton#flat:focus {{ border-color: {c['border']}; }}
QPushButton#flat:checked {{ background: {c['raised']}; font-weight: 600; }}
QPushButton#note {{ background: transparent; border: none; padding: 2px 0; text-align: left; color: {c['muted']}; font-size: {s - 2}px; }}
QPushButton#note:hover {{ color: {c['text']}; }}
QPushButton#chip {{ background: transparent; border: 1px solid {c['border']}; border-radius: 15px; padding: 5px 12px; color: {c['muted']}; font-size: {s - 1}px; }}
QPushButton#chip:hover {{ background: {c['raised']}; color: {c['text']}; }}
QPushButton#chip:checked {{ background: {c['tint']}; color: {c['accent']}; border-color: transparent; }}
QPushButton#suggest {{ text-align: left; padding: 12px 14px; border-radius: 12px; background: transparent; }}
QPushButton#suggest:hover {{ background: {c['panel']}; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
QToolButton:hover {{ background: {c['raised']}; }}
QToolButton:focus {{ border-color: {c['border']}; }}
QToolButton:checked {{ background: {c['tint']}; }}
QToolButton#send {{ background: {c['accent']}; border-radius: 17px; }}
QToolButton#send:disabled {{ background: {c['raised']}; }}
QToolButton#round {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 17px; }}
QToolButton::menu-indicator, QPushButton::menu-indicator {{ image: none; width: 0; }}

QFrame#composer {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 18px; }}
QFrame#composer[focused="true"] {{ border-color: {c['faint']}; }}
QFrame#composer[drop="true"] {{ border: 1px solid {c['accent']}; }}
QFrame#composer QPlainTextEdit {{ background: transparent; border: none; font-size: {s + 1}px; }}
QFrame#bubble {{ background: {c['raised']}; border-radius: 16px; }}
QFrame#card {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#ask {{ background: {c['panel']}; border: 1px solid {c['accent']}; border-radius: 12px; }}
QFrame#file {{ background: {c['raised']}; border-radius: 10px; }}
QFrame#code {{ background: {c['code']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QFrame#code QLabel {{ color: {c['muted']}; font-size: {s - 2}px; }}
QFrame#toast {{ background: {c['raised']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#row {{ border-radius: 8px; }}
QFrame#row:hover, QFrame#row[active="true"] {{ background: {c['raised']}; }}
QFrame#line {{ background: {c['border']}; max-height: 1px; min-height: 1px; border: none; }}

QPlainTextEdit#mono {{ background: {c['code']}; border: none; font-family: {MONO}; font-size: {s - 1}px; }}
QPlainTextEdit, QLineEdit, QComboBox, QSpinBox, QTimeEdit {{ background: {c['panel']}; border: 1px solid {c['border']};
    border-radius: 8px; padding: 6px 9px; selection-background-color: {c['accent']}; selection-color: {c['on_accent']}; }}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTimeEdit:focus {{ border-color: {c['accent']}; }}
QTextBrowser {{ background: transparent; border: none; font-size: {s + 1}px;
    selection-background-color: {c['accent']}; selection-color: {c['on_accent']}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(ARROW_ICON); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['border']}; outline: none;
    selection-background-color: {c['raised']}; selection-color: {c['text']}; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['raised']}; }}
QMenu::item:disabled {{ color: {c['faint']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 5px 8px; }}
QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {c['faint']}; border-radius: 5px; background: {c['panel']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url(CHECK_ICON); }}
QProgressBar {{ background: {c['raised']}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['scroll']}; border-radius: 3px; min-height: 36px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['scroll']}; border-radius: 3px; min-width: 36px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; height: 0; width: 0; }}
"""
