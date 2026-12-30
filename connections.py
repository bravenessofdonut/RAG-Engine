"""Desktop controls for two independent transports. Never persist keys in the repository."""
from concurrent.futures import ThreadPoolExecutor
import json
import platform
import re

from PySide6.QtCore import QTimer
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
        form.addRow(QLabel("본인의 ngrok 개발 도메인과 GitHub OAuth 앱을 사용하세요."))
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
        self.note = QLabel("읽기 전용 · 문서 동기화 후 필요한 연결을 시작하세요.")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(250)
        self.poll()

    def configure(self):
        dialog = Settings(self)
        if dialog.exec():
            self.note.setText("저장 완료 · ngrok 시작 후 원격 주소를 복사하세요.")
        dialog.deleteLater()

    def copy(self, i):
        if self.ends[i].url:
            QApplication.clipboard().setText(self.ends[i].url)
            self.note.setText("MCP 주소를 복사했습니다.")

    def toggle(self, i):
        if self.task:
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
                    self.configure()
                    return
            self.task = self.pool.submit(endpoint.start, data)
        self.note.setText("연결 상태 변경 중…")
        self.poll()

    def poll(self):
        if self.task and self.task.done():
            try:
                url = self.task.result()
                self.note.setText("서버 시작 · 실제 연결은 AI에서 확인하세요." if url else "연결 중지됨")
            except Exception as exc:
                hint = ("ngrok 설치 지원 OS, 토큰, 도메인 및 OAuth 설정 확인"
                        if self.index else "의존성과 8765 포트 사용 여부 확인")
                self.note.setText(f"연결 변경 실패 ({type(exc).__name__}) · {hint}")
            self.task = None
        for i, end in enumerate(self.ends):
            if self.urls[i].text() != end.url:
                self.urls[i].setText(end.url)
            self.buttons[i].setText("중지" if end.url else "시작")
            self.buttons[i].setEnabled(not self.task and (bool(end.url) or self.owner.ready))
        self.config.setEnabled(not self.task and not self.ends[1].url)

    def shutdown(self):
        self.timer.stop()
        for end in reversed(self.ends):
            self.pool.submit(end.stop)
        self.pool.shutdown(wait=True)
