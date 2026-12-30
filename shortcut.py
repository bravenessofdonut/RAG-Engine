"""Create one local desktop launcher, using the Python that installed it."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ENTRY = ROOT / "launch.pyw"


def mac():
    desktop = Path.home() / "Desktop"
    target = desktop / "HyojaRAG.app"
    if os.path.lexists(target):
        sys.exit(f"기존 앱을 보존했습니다. 다시 만들려면 바탕화면에서 이 앱만 옮겨 주세요.\n{target}")
    command = shlex.join(["/usr/bin/nohup", sys.executable, str(ENTRY)])
    command += " </dev/null >/dev/null 2>&1 &"
    literal = command.replace("\\", "\\\\").replace('"', '\\"')
    with tempfile.TemporaryDirectory(dir=desktop) as temp:
        app = Path(temp) / target.name
        subprocess.run(["/usr/bin/osacompile", "-o", str(app),
                        "-e", f'do shell script "{literal}"'], check=True)
        app.rename(target)
    print(target)


def windows():
    executable = Path(sys.executable).with_name("pythonw.exe")
    if not executable.is_file():
        sys.exit("Python 3.12의 pythonw.exe가 필요합니다.")
    script = r"""
    $ErrorActionPreference = 'Stop'
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $file = Join-Path $desktop 'HyojaRAG.lnk'
    if (Test-Path -LiteralPath $file) { throw "Shortcut already exists: $file" }
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($file)
    $link.TargetPath = $env:HYOJA_PY
    $link.Arguments = '"' + $env:HYOJA_ENTRY + '"'
    $link.WorkingDirectory = $env:HYOJA_ROOT
    $link.Description = 'HyojaRAG'
    $link.Save()
    Write-Output $file
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   check=True, env={**os.environ, "HYOJA_PY": str(executable),
                                    "HYOJA_ENTRY": str(ENTRY), "HYOJA_ROOT": str(ROOT)})


if __name__ == "__main__":
    if sys.version_info[:2] != (3, 12):
        sys.exit("Python 3.12로 실행해 주세요.")
    if not ENTRY.is_file() or not (ROOT / "start.py").is_file():
        sys.exit("엔진 폴더에 패치를 적용해 주세요.")
    if sys.platform == "darwin":
        mac()
    elif sys.platform == "win32":
        windows()
    else:
        sys.exit("macOS와 Windows를 지원합니다.")
