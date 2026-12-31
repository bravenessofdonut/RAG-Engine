"""Offline guide for the installed version of the application."""
from pathlib import Path
import re

from PySide6.QtGui import QKeySequence
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPushButton, QTextBrowser, QVBoxLayout)


class Guide(QDialog):
    def __init__(self, parent, name):
        super().__init__(parent)
        self.setWindowTitle(name + " · 도움말")
        self.resize(860, 610)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        top = QHBoxLayout()
        top.addWidget(QLabel("<h2>" + name + " 사용법</h2>"))
        top.addStretch()
        search = QLineEdit()
        search.setClearButtonEnabled(True)
        search.setPlaceholderText("목차와 본문 검색 · 도구 이름, 동기화…")
        search.setMinimumWidth(270)
        top.addWidget(search)
        root.addLayout(top)
        body = QHBoxLayout()
        self.toc = QListWidget()
        self.toc.setFixedWidth(196)
        self.page = QTextBrowser()
        self.page.setOpenLinks(False)
        self.page.setOpenExternalLinks(False)
        body.addWidget(self.toc)
        body.addWidget(self.page, 1)
        root.addLayout(body, 1)
        self.setStyleSheet("""
            QDialog {background:#f5f8f7; color:#153c38}
            QListWidget, QTextBrowser {background:white; color:#203634;
                border:1px solid #dbe6e2; border-radius:8px; padding:8px}
            QListWidget::item {padding:9px 5px; border-radius:5px}
            QListWidget::item:selected {background:#086e62; color:white}
            QTextBrowser {font-size:15px; padding:14px}
        """)
        self.page.document().setDocumentMargin(10)
        footer = QHBoxLayout()
        footer.addWidget(QLabel("설치 폴더의 README.md  ·  F1 도움말"))
        footer.addStretch()
        close = QPushButton("닫기")
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        footer.addWidget(close)
        root.addLayout(footer)
        self.toc.currentRowChanged.connect(self.show_page)
        search.textChanged.connect(self.filter_pages)
        self.search = search

    def reload(self):
        try:
            raw = Path(__file__).with_name("README.md").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            raw = "설치 폴더에서 README.md를 읽지 못했습니다. 파일과 UTF-8 인코딩을 확인하세요."
        # The numbered text beneath each GitHub diagram describes the same flow.
        raw = re.sub(r"(?ms)^```mermaid\s*\n.*?^```[ \t]*$", "", raw)
        self.pages = []
        for part in re.split(r"(?m)(?=^## )", raw.strip()):
            if part.strip():
                label = part.splitlines()[0][3:] if part.startswith("## ") else "시작하기"
                self.pages.append((label, part))
        self.search.clear()
        self.filter_pages("")
        self.search.setFocus()

    def filter_pages(self, text):
        self.toc.clear()
        self.visible = [(title, md) for title, md in self.pages
                        if text.strip().casefold() in (title + md).casefold()]
        for title, md in self.visible:
            self.toc.addItem(title)
            self.toc.item(self.toc.count()-1).setToolTip(title)
        if self.visible:
            self.toc.setCurrentRow(0)
        else:
            self.page.setPlainText("일치하는 항목이 없습니다. 검색어를 줄여 보세요.")

    def show_page(self, row):
        if row < 0:
            return
        flags = QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML
        self.page.document().setMarkdown(self.visible[row][1], flags)
        self.page.verticalScrollBar().setValue(0)


def add_help_button(parent, header, name):
    button = QPushButton("?")
    button.setAccessibleName("도움말")
    button.setToolTip("사용법과 MCP 도구 설명 (F1)")
    button.setShortcut(QKeySequence("F1"))
    button.setFixedSize(32, 32)
    button.setStyleSheet("""
        QPushButton {padding:0; margin:0; border-radius:16px; background:#e0eeea;
                     color:#08665b; font-size:18px; font-weight:700}
        QPushButton:hover, QPushButton:focus {background:#08665b; color:white}
    """)
    def open_guide():
        if not hasattr(parent, "_local_guide"):
            parent._local_guide = Guide(parent, name)
        guide = parent._local_guide
        if not guide.isVisible():
            guide.reload()
        guide.showNormal()
        guide.raise_()
        guide.activateWindow()
    button.clicked.connect(open_guide)
    header.addWidget(button)
