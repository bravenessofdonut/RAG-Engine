"""One repository per process. A selection takes effect on next launch."""
import hashlib
import os
from pathlib import Path
import re
import tempfile

APP = "HyojaRAG"
DEFAULT = "bravenessofdonut/HyojaRAG"
ROOT = (Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else
        Path.home() / "Library/Application Support") / APP
CONFIG = ROOT / "repository.txt"


def parse(value):
    value = value.strip().removesuffix("/")
    match = re.fullmatch(
        r"(?:(?i:https://github[.]com)/)?([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,104})",
        value)
    if not match:
        raise ValueError("GitHub 저장소 HTTPS 주소 또는 소유자/저장소를 입력하세요.")
    owner, name = match.groups()
    name = name.removesuffix(".git")
    if owner.endswith("-") or name in ("", ".", "..") or len(name) > 100:
        raise ValueError("저장소 이름을 확인하세요.")
    slug = owner + "/" + name
    return DEFAULT if slug.casefold() == DEFAULT.casefold() else slug


try:
    REPO = parse(CONFIG.read_text(encoding="utf-8"))
except FileNotFoundError:
    REPO = DEFAULT

WEB = "https://github.com/" + REPO
URL = WEB + ".git"


def data_root(root):
    if REPO == DEFAULT:
        return root
    key = hashlib.sha256(REPO.casefold().encode()).hexdigest()
    return root / "projects" / key


def choose(parent):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    value, ok = QInputDialog.getText(
        parent, "문서 저장소 변경",
        f"현재 저장소  {REPO}  ·  main\nGitHub URL 또는 소유자/저장소\n"
        "이 앱만 변경됩니다. 저장하면 창이 닫히며 다음 실행부터 적용됩니다.",
        text=WEB)
    if not ok:
        return
    try:
        repo = parse(value)
        if QMessageBox.question(
                parent, "문서 저장소 확인",
                f"https://github.com/{repo}\n\nmain 브랜치를 사용합니다. 이전 데이터는 보존됩니다.\n"
                "MCP 주소와 허용 계정은 유지됩니다. 연결 전 공개 범위를 확인하세요.\n"
                "저장하고 종료할까요?", QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            return
        ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", encoding="utf-8", delete=False) as f:
            f.write(repo + "\n")
        try:
            os.replace(f.name, CONFIG)
        finally:
            Path(f.name).unlink(missing_ok=True)
    except (ValueError, OSError) as exc:
        QMessageBox.warning(parent, "저장소 변경 실패", str(exc))
        return
    parent.close()
