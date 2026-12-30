"""Desktop search. Only the worker owns Qdrant and the embedding session."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from html import escape
from queue import Empty, SimpleQueue
import sys

from filelock import FileLock, Timeout
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QComboBox, QTabWidget, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from documents import sync
from encoder import Encoder
from engine import Engine
from rag import default_home
from connections import Connections
from mcp_bridge import IndexedRevision, matching_path, read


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
        repo = home / "repository"
        context = read(db, repo, "context")["required_context"]
        paths = sorted(db.state["files"])
        summary = f"{note}   ·   문서 {len(paths)}개   ·   {count}개 청크   ·   {db.state['commit'][:8]}"
        return count, summary, paths, context

    def original(self, path):
        state = self.engine.state
        name = matching_path(state["files"], path)
        repo = default_home() / "main/repository"
        return IndexedRevision(repo, state["commit"]).text(name)

    def find(self, query):
        return self.engine.search(query, 5)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HyojaRAG · 문서 검색")
        self.resize(880, 690)
        self.setMinimumSize(600, 540)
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
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        search_page = QWidget()
        search_layout = QVBoxLayout(search_page)
        self.tabs.addTab(search_page, "검색")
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
        search_layout.addLayout(row)
        self.results = QTextBrowser()
        self.results.setPlaceholderText("검색한 문서의 출처와 원문이 여기에 표시됩니다.")
        search_layout.addWidget(self.results, 1)

        policy_page = QWidget()
        policy_layout = QVBoxLayout(policy_page)
        self.policy_status = QLabel("동기화 대기 중")
        policy_layout.addWidget(self.policy_status)
        self.policy = QTextBrowser()
        policy_layout.addWidget(self.policy, 1)
        self.tabs.addTab(policy_page, "필수 지침")

        docs_page = QWidget()
        docs_layout = QVBoxLayout(docs_page)
        self.paths = QComboBox()
        self.paths.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.paths.setMinimumContentsLength(15)
        docs_layout.addWidget(self.paths)
        self.original = QTextBrowser()
        self.original.setPlaceholderText("인덱싱한 문서를 선택하면 원문이 표시됩니다.")
        docs_layout.addWidget(self.original, 1)
        self.tabs.addTab(docs_page, "전체 문서")
        self.preview = None
        self.preview_ok = False
        self.search_count = 0
        self.policy_count = 0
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
        self.tabs.currentChanged.connect(self.change_page)
        self.paths.currentIndexChanged.connect(self.load_original)
        self.setStyleSheet("""
            QWidget {background:#f3f6f5; color:#203a35; font-size:14px}
            QTabWidget::pane {border:0; border-top:1px solid #cddbd6}
            QTabBar::tab {padding:9px 16px; color:#526961}
            QTabBar::tab:selected {border-bottom:3px solid #006858; color:#006858; font-weight:600}
            QComboBox {background:white; border:1px solid #cddbd6; padding:7px}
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

    def change_page(self, *_):
        if self.tabs.currentIndex() == 2 and not self.preview_ok and self.preview is None:
            self.load_original()
        self.update_footer()

    def update_footer(self):
        tab = self.tabs.currentIndex()
        self.copy.setText(("결과 복사", "지침 복사", "원문 복사")[tab])
        self.copy.setEnabled(bool((self.search_count, self.policy_count, self.preview_ok)[tab]))
        self.caption.setText((f"관련 문서 {self.search_count}건" if self.search_count else "HyojaRAG / main",
                              f"전달 가능한 지침 {self.policy_count}건",
                              f"인덱싱된 문서 {self.paths.count()}건")[tab])

    def show_context(self, paths, context):
        labels = {"ready": "정상", "missing": "지침 없음", "incomplete": "일부 누락"}
        reasons = {
            "missing_core_document": "공통 지침 누락",
            "too_many_required_documents": "문서 수 초과",
            "unreadable_or_oversized_document": "읽기 실패 또는 파일 크기 초과",
            "empty_document": "빈 문서",
            "required_context_too_long": "본문 길이 초과",
        }
        status = labels[context["status"]]
        self.policy_count = len(context["documents"])
        self.policy_status.setText(f"MCP 필수 지침 · {status} · {self.policy_count}개 전달 가능")
        self.tabs.setTabText(1, f"필수 지침 · {status}")
        blocks = [f'{item["path"]} — {reasons.get(item["reason"], item["reason"])}'
                  for item in context["unavailable"]]
        blocks.extend(f'{item["path"]}\n\n{item["text"]}' for item in context["documents"])
        self.policy.setPlainText("\n\n────────────\n\n".join(blocks))
        previous = self.paths.currentText()
        self.paths.blockSignals(True)
        self.paths.clear()
        self.paths.addItems(paths)
        if previous in paths:
            self.paths.setCurrentIndex(paths.index(previous))
        self.paths.blockSignals(False)
        self.paths.setEnabled(bool(paths))
        self.tabs.setTabText(2, f"전체 문서 ({len(paths)})")
        self.change_page()

    def load_original(self, *_):
        if self.preview is not None:
            self.preview.cancel()
            self.preview = None
        self.preview_ok = False
        self.original.clear()
        if self.paths.isEnabled() and self.paths.currentIndex() >= 0:
            self.original.setPlainText("원문을 불러오는 중…")
            self.preview = self.pool.submit(self.library.original, self.paths.currentText())
        self.update_footer()

    def poll_preview(self):
        if self.preview is None or not self.preview.done():
            return
        job, self.preview = self.preview, None
        try:
            body = job.result()
            self.original.setPlainText(body or "빈 문서입니다.")
            self.preview_ok = bool(body)
        except Exception as error:
            self.original.setPlainText(f"원문을 불러올 수 없습니다. {error}")
        self.update_footer()

    def begin(self, action, *args):
        self.results.clear()
        self.search_count = 0
        self.caption.setText("HyojaRAG / main")
        for item in (self.go, self.refresh, self.question, self.copy):
            item.setEnabled(False)
        self.syncing = not args
        self.status.setText("동기화 준비 중…" if self.syncing else "검색 중…")
        self.job = self.pool.submit(action, *args)

    def update_index(self):
        if not self.job:
            self.ready = False
            self.paths.setEnabled(False)
            self.load_original()
            self.policy.clear()
            self.policy_count = 0
            self.policy_status.setText("동기화 중…")
            self.tabs.setTabText(1, "필수 지침")
            self.tabs.setTabText(2, "전체 문서")
            self.begin(self.library.refresh)

    def search(self):
        text = self.question.text().strip()
        if text and self.ready and not self.job:
            self.begin(self.library.find, text)

    def poll(self):
        self.poll_preview()
        if self.closing and not self.job and self.preview is None:
            self.close()
            return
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
                count, self.summary, paths, context = result
                self.show_context(paths, context)
                self.ready = bool(count)
                if not count:
                    self.results.setPlainText("main에 Markdown 문서를 올린 뒤 문서 동기화를 눌러 주세요.")
            else:
                self.show_hits(result)
            self.status.setText(self.summary)
        except Exception as error:
            reason = ("다른 검색 창이나 CLI를 종료한 뒤 다시 시도하세요."
                      if isinstance(error, Timeout) else str(error))
            if self.syncing:
                self.paths.clear()
                self.policy_status.setText("동기화 실패 · 필수 지침을 확인할 수 없습니다.")
                self.tabs.setCurrentIndex(0)
            self.status.setText("동기화 실패" if self.syncing else "검색 실패")
            self.results.setPlainText(reason + "\n\nGit과 네트워크 상태를 확인하거나 다시 시도하세요.")
        self.refresh.setEnabled(True)
        self.question.setEnabled(self.ready)
        self.go.setEnabled(self.ready)
        self.update_footer()
        if self.tabs.currentIndex() == 0:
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
        self.search_count = len(hits)

    def copy_results(self):
        view = (self.results, self.policy, self.original)[self.tabs.currentIndex()]
        QApplication.clipboard().setText(view.toPlainText())
        self.caption.setText("복사했습니다.")

    def closeEvent(self, event):
        if self.job or self.preview is not None:
            self.closing = True
            self.tabs.setEnabled(False)
            self.refresh.setEnabled(False)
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
