"""Desktop search. Only the worker owns Qdrant and the embedding session."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from html import escape
from queue import Empty, SimpleQueue
import sys

from filelock import FileLock, Timeout
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from documents import sync
from encoder import Encoder
from engine import Engine
from rag import default_home
from connections import Connections


class Library:
    def __init__(self):
        self.stack = ExitStack()
        self.engine = None
        self.messages = SimpleQueue()

    def refresh(self):
        base = default_home()
        home = base / "main"
        home.mkdir(parents=True, exist_ok=True)
        if self.engine is None:
            try:
                self.stack.enter_context(FileLock(str(home / "write.lock"), timeout=0))
                self.messages.put("임베딩 모델 준비 중 · 최초 다운로드에 시간이 걸릴 수 있습니다")
                with FileLock(str(base / "model.lock"), timeout=600):
                    model = Encoder(base / "models")
                self.engine = Engine(home, model)
                self.stack.callback(self.engine.close)
            except BaseException:
                self.stack.close()
                raise
        db = self.engine
        self.messages.put("GitHub에서 문서 확인 중…")
        try:
            commit = sync(home / "repository")
            self.messages.put("변경 문서 인덱싱 중…")
            added, removed = db.index(home / "repository", commit)
            note = f"동기화 완료   ·   신규/수정 {added}   ·   삭제 {removed}"
        except Exception as exc:
            if not db.state or db.state.get("version") != db.version:
                raise
            note = f"동기화 실패 · 저장된 자료 사용 중 ({exc})"
        count = len(db.active())
        return count, f"{note}   ·   {count}개 청크   ·   {db.state['commit'][:8]}"

    def find(self, query):
        return self.engine.search(query, 5)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HyojaRAG · 문서 검색")
        self.resize(840, 620)
        self.setMinimumSize(560, 420)
        self.library = Library()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.ready = self.closing = False
        self.summary = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)
        header = QHBoxLayout()
        title = QLabel("HyojaRAG")
        title.setStyleSheet("font-size:24px;font-weight:700;color:#143e38")
        header.addWidget(title)
        header.addStretch()
        self.refresh = QPushButton("문서 동기화")
        self.refresh.clicked.connect(self.update_index)
        header.addWidget(self.refresh)
        layout.addLayout(header)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.connections = Connections(self, default_home())
        layout.addWidget(self.connections)
        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText("질문을 입력하고 Enter를 누르세요")
        self.question.setClearButtonEnabled(True)
        self.question.returnPressed.connect(self.search)
        row.addWidget(self.question)
        self.go = QPushButton("검색")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.search)
        row.addWidget(self.go)
        layout.addLayout(row)
        self.results = QTextBrowser()
        self.results.setPlaceholderText("검색한 문서의 출처와 원문이 여기에 표시됩니다.")
        layout.addWidget(self.results, 1)
        footer = QHBoxLayout()
        self.caption = QLabel("HyojaRAG / main")
        footer.addWidget(self.caption)
        footer.addStretch()
        self.copy = QPushButton("결과 복사")
        self.copy.setEnabled(False)
        self.copy.clicked.connect(self.copy_results)
        footer.addWidget(self.copy)
        self.quit = QPushButton("종료")
        self.quit.clicked.connect(self.close)
        footer.addWidget(self.quit)
        layout.addLayout(footer)
        self.setStyleSheet("""
            QWidget {background:#f3f6f5; color:#203a35; font-size:14px}
            QLineEdit,QTextBrowser,QPushButton {background:white; border:1px solid #cddbd6;
                border-radius:8px; padding:10px;}
            QTextBrowser {padding:15px; font-size:15px}
            QLineEdit:focus {border-color:#007564}
            QPushButton:hover {background:#e1efeb}
            QPushButton#primary {background:#006858; color:white; padding:10px 23px}
            QPushButton:disabled, QPushButton#primary:disabled {background:#e6ebe9;color:#788985}
        """)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)
        self.update_index()

    def begin(self, action, *args):
        self.results.clear()
        self.caption.setText("HyojaRAG / main")
        for item in (self.go, self.refresh, self.question, self.copy):
            item.setEnabled(False)
        self.syncing = not args
        self.status.setText("동기화 준비 중…" if self.syncing else "검색 중…")
        self.job = self.pool.submit(action, *args)

    def update_index(self):
        if not self.job:
            self.ready = False
            self.begin(self.library.refresh)

    def search(self):
        text = self.question.text().strip()
        if text and self.ready and not self.job:
            self.begin(self.library.find, text)

    def poll(self):
        if not self.job:
            return
        try:
            while True:
                message = self.library.messages.get_nowait()
                if not self.closing:
                    self.status.setText(message)
        except Empty:
            pass
        if not self.job.done():
            return
        job, self.job = self.job, None
        if self.closing:
            self.close()
            return
        try:
            result = job.result()
            if self.syncing:
                count, self.summary = result
                self.ready = bool(count)
                if not count:
                    self.results.setPlainText("main에 Markdown 문서를 올린 뒤 문서 동기화를 눌러 주세요.")
            else:
                self.show_hits(result)
            self.status.setText(self.summary)
        except Exception as error:
            reason = ("다른 검색 창이나 CLI를 종료한 뒤 다시 시도하세요."
                      if isinstance(error, Timeout) else str(error))
            self.status.setText("동기화 실패" if self.syncing else "검색 실패")
            self.results.setPlainText(reason + "\n\nGit과 네트워크 상태를 확인하거나 다시 시도하세요.")
        self.refresh.setEnabled(True)
        self.question.setEnabled(self.ready)
        self.go.setEnabled(self.ready)
        self.question.setFocus()

    def show_hits(self, hits):
        blocks = []
        for row in hits:
            score = row["cosine"]
            label = "키워드" if score is None else f"코사인 {score:.3f}"
            body = escape(row["text"]).replace("\n", "<br>")
            blocks.append(f'<small style="color:#57746c">{escape(row["path"])} · {label}</small>'
                          f'<h3 style="color:#006858">{escape(row["title"])}</h3><p>{body}</p>')
        self.results.setHtml("<hr>".join(blocks) or "검색 결과가 없습니다.")
        self.caption.setText(f"관련 문서 {len(hits)}건")
        self.copy.setEnabled(bool(hits))

    def copy_results(self):
        QApplication.clipboard().setText(self.results.toPlainText())
        self.caption.setText("검색 결과를 복사했습니다.")

    def closeEvent(self, event):
        if self.job:
            self.closing = True
            self.status.setText("현재 작업을 마치고 종료합니다…")
            event.ignore()
            return
        self.timer.stop()
        self.connections.shutdown()
        self.pool.submit(self.library.stack.close).result()
        self.pool.shutdown()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())
