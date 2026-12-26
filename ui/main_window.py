"""La ventana: barra lateral + chat o ajustes. Sin lógica de conversación (esa vive en main.py)."""
from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from ui.chat_page import ChatPage
from ui.icons import icon_file
from ui.sidebar import Sidebar
from ui.theme import THEME, stylesheet
from ui.widgets import Toast


class MainWindow(QMainWindow):
    sidebar_changed = Signal(bool)

    def __init__(self, settings_page):
        super().__init__()
        self.setWindowTitle("JARVIS")
        self.resize(1120, 780)
        self.setMinimumSize(640, 520)
        self.sidebar = Sidebar()
        self.chat = ChatPage()
        self.settings = settings_page
        self.pages = QStackedWidget()
        self.pages.addWidget(self.chat)
        self.pages.addWidget(self.settings)
        root = QWidget()
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

        self.sidebar.toggled.connect(self.toggle_sidebar)
        self.chat.sidebar_requested.connect(self.toggle_sidebar)
        self.sidebar.open_settings.connect(lambda: self.show_settings("general"))
        self.chat.composer.open_settings.connect(self.show_settings)
        self.chat.composer.notice.connect(self.toast.show_message)
        self.chat.files_dropped.connect(self.chat.composer.add_paths)
        self.settings.closed.connect(self.show_chat)
        for keys, slot in (("Ctrl+N", self.sidebar.new_chat.emit), ("Ctrl+B", self.toggle_sidebar),
                           ("Ctrl+K", self.focus_search), ("Ctrl+,", lambda: self.show_settings("general")),
                           ("Esc", self._escape)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        THEME.changed.connect(self.restyle)
        self.restyle()

    def restyle(self):
        self.setStyleSheet(stylesheet().replace("CHECK_ICON", icon_file("check", THEME["on_accent"], 17))
                           .replace("ARROW_ICON", icon_file("chevron", THEME["muted"], 14)))

    def set_sidebar(self, visible):
        self.sidebar.setVisible(visible)
        self.chat.side_btn.setVisible(not visible)

    def toggle_sidebar(self):
        visible = self.sidebar.isHidden()
        self.set_sidebar(visible)
        self.sidebar_changed.emit(visible)

    def focus_search(self):
        if self.sidebar.isHidden():
            self.toggle_sidebar()
        self.sidebar.search.setFocus()
        self.sidebar.search.selectAll()

    def show_settings(self, section="general"):
        self.settings.load()
        self.settings.open(section)
        self.pages.setCurrentWidget(self.settings)

    def show_chat(self):
        self.pages.setCurrentWidget(self.chat)
        self.chat.composer.input.setFocus()

    def _escape(self):
        if self.pages.currentWidget() is self.settings:
            self.show_chat()
        else:
            self.chat.composer.stop.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.place()
