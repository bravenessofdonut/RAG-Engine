"""A persistent modeless window for the app's existing connection controls."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from project_target import REPO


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

    def present(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
