"""Bootstrap an isolated environment and forward arguments to the CLI."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("Python 3.12로 실행해 주세요.")
    gui = sys.argv[1:] == ["--gui"]
    requirements = ROOT / "requirements.txt"
    stamp = ENV / ".dependencies"
    key = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if gui:
        key = hashlib.sha256((key + (ROOT / "desktop.txt").read_text()).encode()).hexdigest()
        stamp = ENV / ".desktop-dependencies"
    if not PYTHON.exists():
        venv.create(ENV, with_pip=True)
        for marker in (ENV / ".dependencies", ENV / ".desktop-dependencies"):
            marker.unlink(missing_ok=True)
    if not stamp.exists() or stamp.read_text() != key:
        subprocess.run([str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "desktop.txt" if gui else requirements)], check=True)
        stamp.write_text(key)
    cmd = (["-m", "pytest", "-q", str(ROOT / "tests")] if sys.argv[1:] == ["--test"]
           else [str(ROOT / "rag.py"), *sys.argv[1:]])
    if gui:
        cmd = [str(ROOT / "desktop.py")]
    return subprocess.call([str(PYTHON), "-X", "utf8", *cmd])


if __name__ == "__main__":
    sys.exit(main())
