"""Texto con formato: párrafos en Markdown y bloques de código con colores, copiar y guardar."""
import re

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QGuiApplication, QPalette, QSyntaxHighlighter,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextTable)
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QPlainTextEdit, QSizePolicy, QTextBrowser,
                               QVBoxLayout, QWidget)

from ui.theme import THEME
from ui.widgets import IconButton, label

EXT = {"python": "py", "py": "py", "javascript": "js", "js": "js", "typescript": "ts", "json": "json", "bash": "sh",
       "sh": "sh", "powershell": "ps1", "html": "html", "css": "css", "kotlin": "kt", "java": "java", "yaml": "yaml",
       "sql": "sql", "c": "c", "cpp": "cpp", "c++": "cpp", "arduino": "ino", "ino": "ino", "markdown": "md", "rust": "rs"}
_FENCE = re.compile(r"^[ \t]*```([\w+#.-]*)[^\n]*$", re.M)


def split_segments(text: str) -> list:
    """[('text', contenido, '')] o [('code', código, lenguaje)]. Un bloque sin cerrar (en vivo) también es código."""
    out, pos, open_at, lang = [], 0, None, ""
    for m in _FENCE.finditer(text):
        if open_at is None:
            if text[pos:m.start()].strip():
                out.append(("text", text[pos:m.start()].strip("\n"), ""))
            open_at, lang = m.end() + 1, m.group(1)
        else:
            out.append(("code", text[open_at:m.start()].rstrip("\n"), lang))
            open_at, pos = None, m.end()
    if open_at is not None:
        out.append(("code", text[open_at:].rstrip("\n"), lang))
    elif text[pos:].strip():
        out.append(("text", text[pos:].strip("\n"), ""))
    return out


class TextBlock(QTextBrowser):
    """Un párrafo o varios. Crece con su contenido; el desplazamiento es siempre el del chat."""

    def __init__(self):
        super().__init__()
        self._text = None
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._open)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)
        self.setContextMenuPolicy(Qt.NoContextMenu)

    def loadResource(self, kind, url):
        return None     # nunca carga imágenes ni archivos que mencione el modelo

    def _open(self, url: QUrl):
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)

    def set_text(self, text: str, force=False):
        if text == self._text and not force:
            return
        self._text = text
        pal = self.palette()
        pal.setColor(QPalette.Link, QColor(THEME["accent"]))
        pal.setColor(QPalette.Text, QColor(THEME["text"]))
        self.setPalette(pal)
        doc = self.document()
        doc.setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                        | QTextDocument.MarkdownFeature.MarkdownNoHTML)
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.Document)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(142, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor.mergeBlockFormat(fmt)
        self._style_inline_code(doc)
        for frame in doc.rootFrame().childFrames():
            if isinstance(frame, QTextTable):
                f = frame.format()
                f.setBorderBrush(QBrush(QColor(THEME["scroll"])))
                f.setCellPadding(7)
                f.setBorderCollapse(True)
                frame.setFormat(f)
        self._fit()

    @staticmethod
    def _style_inline_code(doc):
        ranges = []
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                f = it.fragment()
                if f.isValid() and f.charFormat().fontFixedPitch():
                    ranges.append((f.position(), f.length()))
                it += 1
            block = block.next()
        for pos, length in ranges:
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.setPosition(pos + length, QTextCursor.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(THEME["raised"]))
            fmt.setFontFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono"])
            c.mergeCharFormat(fmt)

    def _fit(self):
        self.document().setTextWidth(max(40, self.viewport().width()))
        self.setFixedHeight(int(self.document().size().height()) + 4)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit()

    def wheelEvent(self, event):
        event.ignore()


class Highlighter(QSyntaxHighlighter):
    KEYWORDS = (r"\b(def|class|return|if|elif|else|for|while|in|not|and|or|import|from|as|with|try|except|finally|raise|"
                r"pass|break|continue|lambda|yield|async|await|None|True|False|self|function|const|let|var|new|this|"
                r"null|undefined|true|false|void|int|float|double|char|bool|long|unsigned|static|struct|enum|public|"
                r"private|protected|switch|case|default|do|using|namespace|include|define|fun|val|fn|let|mut|impl|"
                r"SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|JOIN|CREATE|TABLE)\b")

    def __init__(self, doc, lang):
        super().__init__(doc)
        self.lang = lang.lower()
        self.rules = [(re.compile(self.KEYWORDS), "accent"), (re.compile(r"\b\d+(\.\d+)?\b"), "warn"),
                      (re.compile(r"\b\w+(?=\()"), "fn"),
                      (re.compile(r"(\"[^\"\n]*\"|'[^'\n]*')"), "ok")]
        hash_comment = self.lang in ("", "python", "py", "bash", "sh", "yaml", "powershell", "ps1", "toml", "ini", "ruby")
        self.comment = re.compile(r"#.*$" if hash_comment else r"//.*$|--\s.*$" if self.lang == "sql" else r"//.*$")

    def highlightBlock(self, text):
        if self.lang in ("text", "texto", "txt", "markdown", "md"):
            return
        for rx, kind in self.rules:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(("#8fb8ff" if THEME.dark else "#2456b8") if kind == "fn" else THEME[kind]))
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(THEME["faint"]))
        for m in self.comment.finditer(text):
            before = text[:m.start()]
            if before.count('"') % 2 == 0 and before.count("'") % 2 == 0:
                self.setFormat(m.start(), len(text) - m.start(), fmt)
                break


class CodeBlock(QFrame):
    MAX_LINES = 26

    def __init__(self, code, lang):
        super().__init__()
        self.setObjectName("code")
        self.lang = lang
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 4, 6, 8)
        col.setSpacing(0)
        head = QHBoxLayout()
        head.addWidget(label(lang or "código"))
        head.addStretch()
        self.copy_btn = IconButton("copy", "Copiar código", self._copy, 28, 16)
        head.addWidget(IconButton("save", "Guardar como archivo", self._save, 28, 16))
        head.addWidget(self.copy_btn)
        col.addLayout(head)
        self.view = QPlainTextEdit()
        self.view.setObjectName("mono")
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setFont(QFont("Consolas"))
        self.highlighter = Highlighter(self.view.document(), lang)
        self.view.wheelEvent = self._wheel
        col.addWidget(self.view)
        self.set_code(code)
        THEME.changed.connect(self._retheme)

    def _retheme(self):
        self.highlighter.rehighlight()
        self._fit()

    def code(self):
        return self.view.toPlainText()

    def set_code(self, code):
        old = self.code()
        if code == old and old:
            return
        if old and code.startswith(old):      # en vivo: solo se agrega lo nuevo
            c = QTextCursor(self.view.document())
            c.movePosition(QTextCursor.End)
            c.insertText(code[len(old):])
        else:
            self.view.setPlainText(code)
        self._fit()

    def _fit(self):
        lines = min(self.view.blockCount(), self.MAX_LINES)
        self.view.ensurePolished()
        block = self.view.document().firstBlock()
        line = max(self.view.blockBoundingRect(block).height(), self.view.fontMetrics().lineSpacing())
        bar = 14 if self.view.horizontalScrollBar().maximum() > 0 else 0
        self.view.setFixedHeight(int(lines * line) + 26 + bar)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()                 # ya con la letra definitiva
        QTimer.singleShot(0, self, self._fit)

    def _wheel(self, event):
        bar = self.view.verticalScrollBar()
        up = event.angleDelta().y() > 0
        if bar.maximum() == 0 or (up and bar.value() == 0) or (not up and bar.value() == bar.maximum()):
            event.ignore()
        else:
            QPlainTextEdit.wheelEvent(self.view, event)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.code())
        self.copy_btn.flash()

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar código", f"codigo.{EXT.get(self.lang.lower(), 'txt')}")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.code())


class MessageBody(QWidget):
    """Muestra una respuesta y se actualiza en vivo reutilizando lo que no cambió."""

    def __init__(self, text=""):
        super().__init__()
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(12)
        self.parts = []       # [(tipo, lenguaje, widget)]
        self.set_text(text)
        THEME.changed.connect(self._retheme)

    def _retheme(self):
        for kind, _, w in self.parts:
            if kind == "text":
                w.set_text(w._text, force=True)

    def set_text(self, text):
        segments = split_segments(text or "")
        for i, (kind, content, lang) in enumerate(segments):
            if i < len(self.parts) and self.parts[i][0] == kind and self.parts[i][1] == lang:
                w = self.parts[i][2]
                w.set_text(content) if kind == "text" else w.set_code(content)
                continue
            self._drop(i)
            if kind == "text":
                w = TextBlock()
                self.col.addWidget(w)
                w.set_text(content)
            else:
                w = CodeBlock(content, lang)
                self.col.addWidget(w)
            self.parts.append((kind, lang, w))
        self._drop(len(segments))

    def _drop(self, start):
        for _, _, w in self.parts[start:]:
            self.col.removeWidget(w)
            w.hide()
            w.deleteLater()
        del self.parts[start:]
