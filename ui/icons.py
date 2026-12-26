"""Iconos de línea dibujados con SVG: se ven igual en cualquier Windows y toman el color del tema."""
import os
import tempfile

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "up": '<path d="M12 19V6M6 11.5 12 5.5l6 6"/>',
    "down": '<path d="M12 5v13M6 12.5l6 6 6-6"/>',
    "stop": '<rect x="7.5" y="7.5" width="9" height="9" rx="1.5" fill="COLOR"/>',
    "mic": '<rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>',
    "sidebar": '<rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M9.5 5v14"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/>',
    "gear": '<path d="M4 7.5h9M17 7.5h3M4 16.5h3M11 16.5h9"/><circle cx="15" cy="7.5" r="2"/><circle cx="9" cy="16.5" r="2"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2.5"/><path d="M15 6V5.500A1.5 1.5 0 0 0 13.500 4h-8A1.500 1.500 0 0 0 4 5.500v8A1.500 1.500 0 0 0 5.500 15H6"/>',
    "check": '<path d="M5 12.500l4.500 4.500L19 7.500"/>',
    "retry": '<path d="M19.500 12a7.500 7.500 0 1 1-2.300-5.400M19.500 4v4h-4"/>',
    "edit": '<path d="M5 19l1-4L16 5l3 3L9 18z"/>',
    "speaker": '<path d="M4 10v4h3.500L12 18V6L7.500 10zM15.500 9.500a4 4 0 0 1 0 5M18 7a8 8 0 0 1 0 10"/>',
    "mute": '<path d="M4 10v4h3.500L12 18V6L7.500 10zM16 10l4 4M20 10l-4 4"/>',
    "dots": '<circle cx="6" cy="12" r="1" fill="COLOR"/><circle cx="12" cy="12" r="1" fill="COLOR"/><circle cx="18" cy="12" r="1" fill="COLOR"/>',
    "close": '<path d="M7 7l10 10M17 7L7 17"/>',
    "file": '<path d="M7 3.500h6.500L18 8v12.500H7zM13 3.500V8.500h5"/>',
    "image": '<rect x="4" y="5" width="16" height="14" rx="2.500"/><circle cx="9" cy="10" r="1.500"/><path d="M5 17l4.500-4 3 2.500L16 12l4 4"/>',
    "video": '<rect x="3.500" y="6" width="12" height="12" rx="2.500"/><path d="M15.500 10.500l5-2.500v8l-5-2.500"/>',
    "folder": '<path d="M4 7.500V18h16V8.500h-8L10 6H4z"/>',
    "save": '<path d="M12 4v11M7.500 11l4.500 4.500 4.500-4.500M5 19.500h14"/>',
    "pin": '<path d="M9 4h6l-1 6 3 3H7l3-3zM12 13v7"/>',
    "chevron": '<path d="M7 10l5 5 5-5"/>',
}


def pixmap(name: str, color: str, size: int = 20) -> QPixmap:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{PATHS[name].replace("COLOR", color)}</svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(name: str, color: str, size: int = 20) -> QIcon:
    ic = QIcon(pixmap(name, color, size))
    ic.addPixmap(pixmap(name, color, size), QIcon.Disabled)
    return ic


def icon_file(name: str, color: str, size: int) -> str:
    """Las casillas y listas necesitan un archivo de imagen para la hoja de estilos."""
    path = os.path.join(tempfile.gettempdir(), f"jarvis_{name}_{color.strip('#')}.png")
    if not os.path.exists(path):
        pm = QPixmap(pixmap(name, color, size))
        pm.setDevicePixelRatio(1)
        pm.scaled(QSize(size, size), Qt.KeepAspectRatio, Qt.SmoothTransformation).save(path)
    return path.replace("\\", "/")
