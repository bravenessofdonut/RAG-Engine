# HyojaRAG 바탕화면 실행

Python 3.12와 Git이 설치된 PC에서 엔진 폴더를 연다. 아래 명령 중 하나를 한 번 실행한다.

- macOS 터미널에서 `python3.12 shortcut.py`
- Windows PowerShell에서 `py -3.12 shortcut.py`

스크립트가 OS를 감지해 macOS는 HyojaRAG.app, Windows는 HyojaRAG.lnk를 바탕화면에 만든다.
맥에서는 바탕화면과 문서 폴더 접근 승인이 필요할 수 있다.
아이콘을 두 번 클릭하면 기존 GUI가 실행되어 문서를 동기화한다. 설치 중에는 별도 창이 없으니 첫 실행 시 기다린다.
실패 시 macOS는 ~/Library/Application Support/HyojaRAG/launcher.log, Windows는 %LOCALAPPDATA%\\HyojaRAG\\launcher.log를 확인한다.

바로가기는 현재 컴퓨터의 엔진과 Python 경로를 참조한다. 팀원마다 설치하고 프로젝트를 옮기면 이전 바로가기를 지운 뒤 다시 생성한다.
같은 이름이 이미 있으면 덮어쓰지 않는다. 바로가기만 삭제해도 문서와 DB는 유지된다.
