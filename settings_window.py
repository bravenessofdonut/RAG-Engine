"""A persistent modeless window for the app's existing connection controls."""
import subprocess
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from project_target import REPO, ROOT, data_root
from PySide6.QtWidgets import (QDialogButtonBox, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit)
from PySide6.QtCore import QTimer
import personal
import policy
from mcp_bridge import IndexedRevision


def load_personal(repo, commit, remote_login):
    login = remote_login or personal.account()
    selected = personal.settings(repo)["users"].get(login, [])
    prefix = policy.PERSONAL + login + "/"
    paths = {p for p in policy.tree(repo, commit) if p.startswith(prefix) and p.endswith(".md")}
    revision = IndexedRevision(repo, commit)
    previews = {}
    for path in sorted(paths.union(selected)):
        if not path.startswith(prefix):
            raise ValueError("소유자 불일치")
        try:
            previews[path] = revision.text(path, max_bytes=32003)
        except (OSError, ValueError, subprocess.SubprocessError):
            previews[path] = "읽을 수 없는 문서 · 복구하거나 선택을 해제하세요."
    return login, selected, previews


class SettingsWindow(QDialog):
    def __init__(self, owner, connections):
        super().__init__(owner)
        self.setWindowTitle("HyojaRAG · 설정")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setModal(False)
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        def section(title):
            label = QLabel(title)
            label.setStyleSheet("font-size:15px;font-weight:700;color:#155e55")
            layout.addWidget(label)

        def hint(text):
            label = QLabel(text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setStyleSheet("font-size:13px;color:#526861")
            layout.addWidget(label)

        section("MCP 연결")
        hint(REPO + "  /  main")
        layout.addWidget(connections)
        # Move the same controls, retaining their signal bindings and saved state.
        section("앱 실행 시 자동 시작")
        startup = QHBoxLayout()
        for box, title in ((connections.auto_local, "로컬 MCP"),
                           (connections.auto_remote, "ngrok")):
            box.setText(title)
            startup.addWidget(box)
        startup.addStretch()
        layout.addLayout(startup)
        section("문서 동기화")
        self.auto_sync = QCheckBox("90초마다 main 변경 확인")
        key = connections.key + "autoSync"
        self.auto_sync.setChecked(connections.prefs.value(key, True, type=bool))
        self.auto_sync.toggled.connect(lambda enabled: connections.prefs.setValue(key, enabled))
        layout.addWidget(self.auto_sync)
        hint("앱을 열 때는 항상 동기화합니다. 새 커밋이 있을 때만 색인을 갱신합니다.")
        self.owner = owner
        profile = QHBoxLayout()
        for title, remote in (("로컬 개인 컨텍스트", False), ("원격 개인 컨텍스트", True)):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, mode=remote: self.edit_personal(mode))
            profile.addWidget(button)
        layout.addLayout(profile)
        layout.addStretch()
        footer = QHBoxLayout()
        note = QLabel("설정창을 닫아도 연결은 유지됩니다.")
        note.setStyleSheet("color:#526861;font-size:13px")
        footer.addWidget(note, 1)
        close = QPushButton("닫기")
        close.clicked.connect(self.hide)
        footer.addWidget(close)
        layout.addLayout(footer)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.resize(680, self.sizeHint().height())

    def edit_personal(self, remote):
        from connections import credentials
        from concurrent.futures import ThreadPoolExecutor
        repo = data_root(ROOT) / "main/repository"
        engine = self.owner.library.engine
        if not engine or not engine.state.get("commit"):
            QMessageBox.warning(self, "컨텍스트", "먼저 문서를 동기화하세요.")
            return
        login = ""
        if remote:
            try:
                data = credentials()
            except Exception:
                QMessageBox.warning(self, "컨텍스트", "원격 계정 설정을 읽을 수 없습니다.")
                return
            if not data:
                QMessageBox.warning(self, "컨텍스트", "먼저 원격 계정을 설정하세요.")
                return
            login = data["login"].lower()
        dialog = QDialog(self)
        dialog.setWindowTitle("개인 컨텍스트")
        dialog.resize(520, 490)
        layout = QVBoxLayout(dialog)
        label = QLabel("계정과 컨텍스트를 확인하는 중…")
        layout.addWidget(label)
        items = QListWidget()
        layout.addWidget(items)
        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        layout.addWidget(preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.Save).setEnabled(False)
        layout.addWidget(buttons)
        timer = QTimer(dialog)
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(load_personal, repo, engine.state["commit"], login)

            def populate():
                if not job.done():
                    return
                timer.stop()
                if job.exception():
                    label.setText("GitHub CLI 로그인과 문서 동기화 상태를 확인하세요.")
                    return
                owner, selected, previews = job.result()
                label.setText(f"@{owner} · 사용할 문서를 선택하세요. 전체 해제 시 사용 중지")
                for path in previews:
                    item = QListWidgetItem(path.split("/", 2)[-1], items)
                    item.setData(Qt.UserRole, path)
                    item.setCheckState(Qt.Checked if path in selected else Qt.Unchecked)
                items.currentItemChanged.connect(
                    lambda item, old: preview.setPlainText(previews[item.data(Qt.UserRole)]) if item else None)
                items.setCurrentRow(0)
                if not previews:
                    preview.setPlainText("문방사우에서 첫 개인 컨텍스트를 등록하세요.")
                buttons.button(QDialogButtonBox.Save).setEnabled(True)

            timer.timeout.connect(populate)
            timer.start(100)
            if dialog.exec():
                selected = [items.item(i).data(Qt.UserRole) for i in range(items.count())
                            if items.item(i).checkState() == Qt.Checked]
                try:
                    personal.save(repo, job.result()[0], selected, local=not remote)
                except (ValueError, OSError):
                    QMessageBox.warning(self, "컨텍스트", "개인 설정을 저장하지 못했습니다.")
                else:
                    self.owner.update_index()
            timer.stop()
            dialog.deleteLater()

    def present(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
