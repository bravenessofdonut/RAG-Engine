"""Desktop controls for two independent transports. Never persist keys in the repository."""
from concurrent.futures import ThreadPoolExecutor
import json
import platform
import re

from project_target import REPO, APP, DEFAULT
from PySide6.QtCore import QTimer, QSettings
from PySide6.QtWidgets import QCheckBox, QMessageBox
import hashlib
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QLineEdit, QPushButton, QHBoxLayout, QVBoxLayout, QWidget)
from mcp_bridge import Endpoint


def vault():
    if platform.system() == "Darwin":
        from keyring.backends.macOS import Keyring
    elif platform.system() == "Windows":
        from keyring.backends.Windows import WinVaultKeyring as Keyring
    else:
        raise RuntimeError("Unsupported OS")
    return Keyring()


class Settings(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("HyojaRAG · 원격 연결")
        self.setMinimumWidth(480)
        form = QFormLayout(self)
        form.addRow(QLabel(f"{platform.system()} · {platform.machine()}   /   ngrok + GitHub OAuth"))
        form.addRow(QLabel("GitHub OAuth 콜백 주소 · 입력한 도메인 뒤에 /rag/auth/callback"))
        self.removed = False
        self.inputs = {}
        for name, label in [("origin", "ngrok HTTPS 주소"), ("token", "ngrok Authtoken"),
                            ("login", "허용할 GitHub 아이디"), ("client", "OAuth Client ID"),
                            ("secret", "OAuth Client Secret")]:
            field = QLineEdit()
            if name in ("token", "secret"):
                field.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(label, field)
            self.inputs[name] = field
        self.inputs["origin"].setPlaceholderText("https://example.ngrok-free.app")
        self.info = QLabel("저장 위치 · macOS 키체인 / Windows 자격 증명 관리자")
        self.info.setWordWrap(True)
        form.addRow(self.info)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        forget = QPushButton("저장 정보 삭제")
        forget.clicked.connect(self.forget)
        form.addRow(forget, buttons)
        try:
            for name, value in credentials().items():
                self.inputs[name].setText(value)
        except Exception:
            self.info.setText("시스템 자격 증명 저장소를 열지 못했습니다.")

    def forget(self):
        try:
            if credentials():
                vault().delete_password("HyojaRAG", "remote-v1")
            self.removed = True
            self.reject()
        except Exception:
            self.info.setText("삭제 실패 · 시스템 자격 증명 저장소를 확인하세요.")

    def save(self):
        data = {name: field.text().strip() for name, field in self.inputs.items()}
        data["origin"] = data["origin"].lower().rstrip("/")
        if not all(data.values()) or not re.fullmatch(
                r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", data["origin"]):
            self.info.setText("모든 항목을 채우고 주소는 https://도메인 까지만 입력하세요.")
            return
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,39}", data["login"]):
            self.info.setText("GitHub 아이디는 @ 없이 입력하세요.")
            return
        try:
            vault().set_password("HyojaRAG", "remote-v1", json.dumps(data))
            self.accept()
        except Exception:
            self.info.setText("저장 실패 · 시스템 자격 증명 저장소 접근 권한을 확인하세요.")


def credentials():
    return json.loads(vault().get_password("HyojaRAG", "remote-v1") or "{}")


class Connections(QWidget):
    def __init__(self, owner, base):
        super().__init__(owner)
        self.owner = owner
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.ends = [Endpoint(owner.pool, owner.library, base) for _ in range(2)]
        self.task = None
        self.buttons, self.urls = [], []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.config = QPushButton("원격 설정")
        self.config.clicked.connect(self.configure)
        for i, label in enumerate(["로컬 MCP", "ngrok"]):
            line = QHBoxLayout()
            button = QPushButton("시작")
            button.clicked.connect(lambda checked=False, idx=i: self.toggle(idx))
            field = QLineEdit()
            field.setReadOnly(True)
            field.setPlaceholderText("꺼짐")
            copy = QPushButton("주소 복사")
            copy.clicked.connect(lambda checked=False, idx=i: self.copy(idx))
            name = QLabel(label)
            name.setMinimumWidth(90)
            for widget in (name, field, copy, button):
                line.addWidget(widget)
            if i:
                line.addWidget(self.config)
            layout.addLayout(line)
            self.buttons.append(button)
            self.urls.append(field)
        self.note = QLabel("원격 MCP 경로 · /rag/mcp")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.prefs = QSettings("HyojaRAG", APP)
        project = hashlib.sha256(REPO.casefold().encode()).hexdigest()
        self.key = "projects/" + project + "/"
        self.local_pref = "startLocal" if REPO == DEFAULT else self.key + "startLocal"
        self.auto_local = QCheckBox("앱 실행 시 로컬 MCP 시작")
        self.auto_remote = QCheckBox("앱 실행 시 ngrok 시작")
        self.auto_local.setChecked(self.prefs.value(self.local_pref, False, type=bool))
        self.auto_remote.setChecked(self.prefs.value(self.key+"startRemote", False, type=bool))
        self.auto_local.toggled.connect(self.set_local)
        self.auto_remote.toggled.connect(self.set_remote)
        self.pending = [i for i, box in enumerate((self.auto_local, self.auto_remote))
                        if box.isChecked()]
        self.in_dialog = False
        self.started_ui = False
        self.errors = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(250)
        self.poll()
        self.started_ui = True

    def set_local(self, enabled):
        self.prefs.setValue(self.local_pref, enabled)
        if not enabled and 0 in self.pending:
            self.pending.remove(0)

    def identity(self, data):
        public = [APP, REPO, data["origin"], data["login"], data["client"]]
        return hashlib.sha256(json.dumps(public).encode()).hexdigest()

    def reset_remote(self):
        self.prefs.remove(self.key+"approved")
        self.auto_remote.setChecked(False)
        self.prefs.setValue(self.key+"startRemote", False)
        if 1 in self.pending:
            self.pending.remove(1)

    def approve(self, data, automatic=False):
        marker = self.identity(data)
        if self.prefs.value(self.key+"approved", "") == marker:
            return True
        if automatic:
            self.reset_remote()
            self.note.setText("원격 설정 변경 · ngrok 자동 시작을 다시 선택하세요.")
            return False
        self.in_dialog = True
        try:
            answer = QMessageBox.question(self, "원격 접근 허용",
                f'{REPO} · {data["login"]} 계정의 문서 조회을 허용할까요?\n'
                f'{data["origin"]}\n이 설정에 대한 승인을 기억합니다.',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        finally:
            self.in_dialog = False
        if answer != QMessageBox.Yes:
            return False
        self.prefs.setValue(self.key+"approved", marker)
        return True

    def set_remote(self, enabled):
        if enabled:
            try:
                data = credentials()
                if not data:
                    self.note.setText("원격 설정을 저장한 다음 자동 시작을 선택하세요.")
                enabled = bool(data) and self.approve(data)
            except Exception:
                self.note.setText("원격 설정을 읽지 못했습니다. 자격 증명 저장소를 확인하세요.")
                enabled = False
        if not enabled:
            if 1 in self.pending:
                self.pending.remove(1)
            self.auto_remote.blockSignals(True)
            self.auto_remote.setChecked(False)
            self.auto_remote.blockSignals(False)
        self.prefs.setValue(self.key+"startRemote", enabled)

    def configure(self):
        self.in_dialog = True
        dialog = Settings(self)
        try:
            saved = dialog.exec()
            if saved or dialog.removed:
                self.reset_remote()
                self.note.setText("원격 설정 저장 완료 · 자동 시작은 다시 선택하세요."
                                  if saved else "원격 설정과 자동 시작 승인을 삭제했습니다.")
        finally:
            self.in_dialog = False
            dialog.deleteLater()

    def copy(self, i):
        if self.ends[i].url:
            QApplication.clipboard().setText(self.ends[i].url)
            self.note.setText("MCP 주소를 복사했습니다.")

    def toggle(self, i, automatic=False):
        if self.task or self.in_dialog:
            return
        if not automatic:
            self.errors.clear()
            if i in self.pending:
                self.pending.remove(i)
        if automatic and self.ends[i].url:
            return
        endpoint = self.ends[i]
        self.index = i
        if endpoint.url:
            self.task = self.pool.submit(endpoint.stop)
        else:
            data = None
            if i:
                try:
                    data = credentials()
                except Exception:
                    self.note.setText("자격 증명 저장소를 확인하세요.")
                    return
                if not data:
                    if automatic:
                        self.reset_remote()
                        self.note.setText("ngrok 자동 시작 중지 · 원격 설정을 저장하세요.")
                    else:
                        self.configure()
                    return
                if not self.approve(data, automatic):
                    return
            self.task = self.pool.submit(endpoint.start, data)
        self.note.setText("연결 상태 변경 중…")
        self.poll()

    def poll(self):
        if self.task and self.task.done():
            try:
                url = self.task.result()
                self.note.setText("서버 시작 · 클라이언트에서 연결을 확인하세요." if url else "연결 중지됨")
            except Exception as exc:
                hint = ("ngrok 설치 지원 OS, 토큰, 도메인 및 OAuth 설정 확인"
                        if self.index else "의존성과 8765 포트 사용 여부 확인")
                error = str(exc) if isinstance(exc, RuntimeError) else f"연결 변경 실패 ({type(exc).__name__}) · {hint}"
                self.errors.append(("ngrok" if self.index else "로컬 MCP") + " · " + error)
            self.task = None
            if self.errors:
                self.note.setText(" / ".join(self.errors))
        remote = self.ends[1]
        if not self.task and remote.url and (
                not remote.lease or not remote.lease.alive or not remote.thread.is_alive()):
            self.index = 1
            self.task = self.pool.submit(remote.stop)
            self.note.setText("원격 연결이 끊어졌습니다. 다시 시작하세요.")
        for i, end in enumerate(self.ends):
            if self.urls[i].text() != end.url:
                self.urls[i].setText(end.url)
            self.buttons[i].setText("중지" if end.url else "시작")
            self.buttons[i].setEnabled(not self.task and (bool(end.url) or self.owner.ready))
        self.config.setEnabled(not self.task and not self.ends[1].url)

        if (self.started_ui and self.pending and not self.task and not self.in_dialog
                and self.owner.ready and not getattr(self.owner, "closing", False)
                and QApplication.activeModalWidget() is None):
            self.toggle(self.pending.pop(0), automatic=True)

    def shutdown(self):
        self.pending.clear()
        self.timer.stop()
        for end in reversed(self.ends):
            self.pool.submit(end.stop)
        self.pool.shutdown(wait=True)
