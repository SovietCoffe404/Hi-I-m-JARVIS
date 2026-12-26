"""Barra lateral: conversaciones agrupadas por fecha, búsqueda y ajustes."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from ui.widgets import ElidedLabel, IconButton, button, label, repolish


def group_of(chat) -> str:
    if chat["pinned"]:
        return "Fijadas"
    try:
        day = datetime.fromisoformat(chat["updated"]).date()
    except (TypeError, ValueError):
        return "Anteriores"
    today = date.today()
    if day >= today:
        return "Hoy"
    if day == today - timedelta(days=1):
        return "Ayer"
    return "Últimos 7 días" if day > today - timedelta(days=7) else "Anteriores"


class ChatRow(QFrame):
    def __init__(self, chat, side):
        super().__init__()
        self.setObjectName("row")
        self.chat, self.side = chat, side
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(chat["title"])
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 3, 4, 3)
        row.setSpacing(2)
        self.title = ElidedLabel(chat["title"])
        row.addWidget(self.title, 1)
        self.edit = QLineEdit()
        self.edit.hide()
        self.edit.returnPressed.connect(self._save_name)
        self.edit.editingFinished.connect(self._save_name)
        row.addWidget(self.edit, 1)
        self.menu_btn = IconButton("dots", "Opciones", self._menu, 26, 18)
        policy = self.menu_btn.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.menu_btn.setSizePolicy(policy)
        self.menu_btn.hide()
        row.addWidget(self.menu_btn)

    def set_active(self, on):
        self.setProperty("active", on)
        repolish(self)

    def enterEvent(self, event):
        self.menu_btn.show()

    def leaveEvent(self, event):
        self.menu_btn.hide()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.side.chat_opened.emit(self.chat["id"])

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.side.chat_opened.emit(self.chat["id"])
        elif event.key() == Qt.Key_Delete:
            self.side.chat_deleted.emit(self.chat["id"])
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        self._menu()

    def _menu(self):
        m = QMenu(self)
        cid = self.chat["id"]
        m.addAction("Cambiar nombre", self.start_rename)
        m.addAction("Quitar de fijadas" if self.chat["pinned"] else "Fijar arriba",
                    lambda: self.side.chat_pinned.emit(cid, not self.chat["pinned"]))
        m.addAction("Exportar…", lambda: self.side.chat_exported.emit(cid))
        m.addSeparator()
        m.addAction("Eliminar", lambda: self.side.chat_deleted.emit(cid))
        m.popup(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def start_rename(self):
        self.title.hide()
        self.edit.setText(self.chat["title"])
        self.edit.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def _save_name(self):
        if not self.edit.isVisible():
            return
        self.edit.hide()
        self.title.show()
        name = self.edit.text().strip()
        if name and name != self.chat["title"]:
            self.side.chat_renamed.emit(self.chat["id"], name)


class Sidebar(QWidget):
    new_chat = Signal()
    toggled = Signal()
    open_settings = Signal()
    searched = Signal(str)
    chat_opened = Signal(int)
    chat_deleted = Signal(int)
    chat_exported = Signal(int)
    chat_renamed = Signal(int, str)
    chat_pinned = Signal(int, bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(268)
        self.rows, self.active = {}, None
        col = QVBoxLayout(self)
        col.setContentsMargins(10, 10, 10, 10)
        col.setSpacing(6)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 0, 0)
        head.addWidget(label("JARVIS", "h2"))
        head.addStretch()
        head.addWidget(IconButton("sidebar", "Ocultar barra lateral (Ctrl+B)", self.toggled.emit))
        col.addLayout(head)
        self.new_btn = button("＋  Nueva conversación", None, self.new_chat.emit)
        self.new_btn.setToolTip("Ctrl+N")
        col.addWidget(self.new_btn)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar en tus chats")
        self.search.setToolTip("Ctrl+K")
        self.search.setClearButtonEnabled(True)
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(200)
        self._delay.timeout.connect(lambda: self.searched.emit(self.search.text()))
        self.search.textChanged.connect(lambda _: self._delay.start())
        col.addWidget(self.search)

        self.list = QWidget()
        self.list_col = QVBoxLayout(self.list)
        self.list_col.setContentsMargins(0, 0, 0, 0)
        self.list_col.setSpacing(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.list)
        col.addWidget(scroll, 1)
        self.settings_btn = button("Ajustes", "flat", self.open_settings.emit)
        self.settings_btn.setToolTip("Ctrl+,")
        col.addWidget(self.settings_btn)

    def set_chats(self, chats, searching=False):
        while self.list_col.count():
            w = self.list_col.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.rows, group = {}, None
        for chat in chats:
            if group_of(chat) != group:
                group = group_of(chat)
                self.list_col.addWidget(label(group, "group"))
            row = ChatRow(chat, self)
            self.rows[chat["id"]] = row
            self.list_col.addWidget(row)
        if not chats:
            self.list_col.addWidget(label("Ningún chat coincide." if searching else "Tus chats aparecerán aquí.", "group", True))
        self.list_col.addStretch()
        self.set_active(self.active)

    def set_active(self, chat_id):
        self.active = chat_id
        for cid, row in self.rows.items():
            row.set_active(cid == chat_id)
