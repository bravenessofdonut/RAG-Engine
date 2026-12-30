"""Start the existing UI without a terminal and keep bootstrap diagnostics."""
import os
from pathlib import Path
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parent
WIN = sys.platform == "win32"
HOME = (Path(os.environ["LOCALAPPDATA"]) if WIN else
        Path.home() / "Library/Application Support") / "HyojaRAG"
LOG = HOME / "launcher.log"


def notify():
    message = f"HyojaRAG 시작 실패. 아래 로그를 확인해 주세요.\n{LOG}"
    if WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "HyojaRAG", 16)
    else:
        subprocess.run(["/usr/bin/osascript", "-e",
                        'on run argv', '-e', 'display alert "HyojaRAG" message (item 1 of argv)',
                        '-e', 'end run', message])


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    python = Path(sys.executable)
    env = dict(os.environ, PYTHONUTF8="1")
    if WIN:
        python = python.with_name("python.exe")
    else:
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")
    with LOG.open("w", encoding="utf-8") as log:
        try:
            result = subprocess.run([str(python), str(ROOT / "start.py"), "--gui"],
                                    cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            if result.returncode == 0:
                return
        except OSError:
            traceback.print_exc(file=log)
    notify()


if __name__ == "__main__":
    main()
