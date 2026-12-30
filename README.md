# RAG-Engine 0.1

효자손 팀용 로컬 문서 검색기. Python 3.12와 Git을 먼저 설치한다. macOS에서는 python3.12, Windows에서는 py -3.12가 PATH에서 실행되어야 한다. 가상환경은 엔진 폴더에 생성된다. 최초 설치와 모델 다운로드에는 인터넷과 여유 공간이 필요하다. 설치 폴더를 옮기면 .venv를 새로 만든다.

## macOS
엔진 폴더에서 실행한다.

    bash run.sh --test
    bash run.sh --demo --query "ProfileModule에서 구현체를 어떻게 연결해?"
    bash run.sh --demo
    bash run.sh
    bash run.sh --offline

## Windows PowerShell
엔진 폴더에서 실행한다.

    .\run.cmd --test
    .\run.cmd --demo --query "ProfileModule에서 구현체를 어떻게 연결해?"
    .\run.cmd --demo
    .\run.cmd
    .\run.cmd --offline

## 동작과 확인 방법

- --test는 임시 Git 저장소, 실제 Qdrant Local, 가짜 임베딩으로 동기화·청킹·변경·삭제·중단 복구를 검사한다. 모델 다운로드 없이 동작하며 실제 검색 품질은 평가하지 않는다.
- --demo는 tests/fixtures의 가상 정책 네 건으로 실제 모델을 사용한다. 질문을 입력하고 /q로 종료한다. 같은 명령을 다시 실행하면 신규·수정 0개가 예상된다. '통신이 끊기면 프로필에는 뭘 보여 줘?'는 errors.md, '저장소 구현체를 주입하는 방법'은 injection.md가 상위 3개 안에 드는지 확인한다. release.md는 Hilt를 반복하는 방해 문서다.
- 인자 없이 실행하면 https://github.com/bravenessofdonut/HyojaRAG.git 의 main을 한 번 복제하고 이후 fast-forward로 갱신한다. 원격에 첫 커밋이 있어야 한다. 내려받은 repository는 읽기 전용으로 취급한다. 별도 작업 폴더에서 문서를 수정해 GitHub에 반영한 후 다시 실행한다. 자동 push는 없다. 동기화 실패 시 마지막 정상 인덱스를 사용한다. --offline은 설치와 모델 준비 후에 사용한다.
- --query "질문"으로 단건 검색, --top 5로 최대 문서 수 조정(기본 3). 단어가 겹치지 않아도 가까운 문서를 반환할 수 있다. 유사도는 정답 확률이 아니다.
- 본문은 Markdown 제목 경계와 최대 368토큰(32 중첩)을 사용한다. E5 다국어 모델에 query/passage 접두사를 붙여 CPU로 처리한다. 벡터 순위와 단순 부분 문자열 검색 순위를 합산하고 파일별 최고 청크 하나를 반환한다. 조사 분리나 답변 생성, MCP는 포함하지 않는다.

## 데이터 관리

기본 경로는 macOS ~/Library/Application Support/HyojaRAG, Windows %LOCALAPPDATA%\HyojaRAG. --home 경로로 변경 가능하다. models는 공유하며 main과 demo의 DB는 분리한다. 각 DB는 한 프로세스만 열 수 있다. 모델은 intfloat/multilingual-e5-small의 최초 다운로드 리비전을 로컬에 고정한다. 다른 시기에 설치하면 서로 다른 버전이 선택될 수 있다.

UTF-8 .md만 읽는다. README.md와 숨김 파일은 제외한다. 파일 경로와 내용 해시, 모델·청킹 버전을 비교해 변경분만 처리한다. 새 벡터를 저장한 뒤 index.json을 교체하고 이전 벡터를 정리한다. 처리 중 실패하면 오류를 해결한 후 재실행한다. 기존 DB가 손상된 경우 프로그램을 종료하고 해당 main 또는 demo 폴더를 백업한 뒤 --home으로 새 경로를 지정한다. 원본 문서나 미커밋 변경을 삭제하지 않는다.

## 데스크톱 검색 v0.2

Python 3.12와 Git이 필요하다. macOS는 HyojaRAG.command, Windows는 HyojaRAG.cmd를 더블클릭한다.
macOS 실행 권한이 없다면 엔진 폴더에서 chmod +x HyojaRAG.command 를 실행한다.
터미널에서도 macOS는 bash run.sh --gui, Windows는 .\run.cmd --gui로 열 수 있다.
최초 실행 시 PySide6 Essentials와 검색 의존성을 설치한다. 설치 중에는 터미널 창을 닫지 않는다.

창을 열면 GitHub main을 동기화한다. 문서를 로컬에서 편집했다면 먼저 문서 저장소에 커밋하고 push한다.
기존 v0.1의 제목만 있는 청크를 제거하기 위해 최초 1회 다시 인덱싱한다.
Enter로 검색하고 결과 복사로 출처와 본문을 가져온다. 문서 동기화로 수동 갱신할 수 있다.
종료 시 진행 중인 작업이 끝날 때까지 기다린다. CLI와 동시에 같은 DB를 열 수 없다.

## MCP v0.4

[로컬 MCP 및 ngrok 원격 연결 안내](MCP.md)
