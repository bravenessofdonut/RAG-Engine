# HyojaRAG · MCP 연결

맥과 Windows x64에서 Python 3.12와 Git이 필요하다. 기존 앱을 완전히 종료하고 다시 열면 desktop.txt 변경을 감지해 설치한다. 최초 실행은 터미널에서 macOS는 bash run.sh --gui, Windows는 .\run.cmd --gui로 시작하면 설치 오류를 볼 수 있다. 실행 파일 바로가기도 그대로 사용 가능하다. Windows ARM 네이티브 환경은 ngrok 패키지 자동 설치 대상에서 제외했다.

## 로컬부터 확인하기

동기화 후 로컬 MCP 시작을 누른다. Streamable HTTP 클라이언트에 http://127.0.0.1:8765/mcp 를 등록한다. 이 주소는 같은 컴퓨터의 앱용이다. 인증이 없으므로 신뢰하는 단일 사용자 컴퓨터에서만 켠다. 브라우저 Origin 요청은 차단한다. 이 포트를 별도 터널로 열지 않는다.

Claude Code 예시

    claude mcp add --transport http hyojarag http://127.0.0.1:8765/mcp

앱을 켜 둔 상태에서 get_work_context, get_required_context, list_documents, search_knowledge, get_document를 요청한다. 검색어 예시는 “회의에서 확정된 아키텍처 변경 사항을 어떻게 반영해?”다. 현재 커밋의 상대 경로와 본문을 확인한다. UI에서 동기화한 이후 다음 질문에 반영된다.

## 필수 프로젝트 컨텍스트

문서 저장소의 `필수지침/프로젝트-공통-지침.md`를 기본 컨텍스트로 사용한다. 같은 폴더 아래의 추가 마크다운도 필수 컨텍스트에 포함된다. 컨텍스트 추가와 수정은 문서 저장소의 PR 및 동기화로 반영된다.

| 도구 | 제공 내용 |
| --- | --- |
| `get_work_context` | 작업 내용, 분류 목록, 대상 모듈로 필수 컨텍스트·범위별 원문·관련 문단을 한 번에 조회 |
| `get_rules` | 기존 단일 분류 컨텍스트 조회 |
| `get_required_context` | 필수 컨텍스트의 전체 본문, 상태, 인덱스 커밋 |
| `search_knowledge` | 관련 문서 검색 결과, 필수 컨텍스트 |
| `list_documents` | 인덱싱된 문서 목록, 필수 컨텍스트 |
| `get_document` | 문서 원문, 필수 컨텍스트 |

조회 응답의 `required_context`에는 `status`, `paths`, `documents`, `unavailable`이 포함된다. `ready`는 필수 문서가 모두 읽힌 상태, `missing`은 인덱스나 필수 문서가 없는 상태, `incomplete`는 기본 컨텍스트 누락 또는 일부 읽기 오류·크기 제한 초과 상태다.

필수 컨텍스트가 불완전하면 MCP는 검색 결과, 원문, 작업 컨텍스트 제공을 중단한다. 경로 목록은 누락 확인용으로 제공한다. 필수 컨텍스트를 읽었어도 분류 또는 요청한 범위의 컨텍스트를 확인하지 못하면 해당 응답에 `blocked: true`가 표시된다. AI는 작업을 중단하고 `message`, `reason`, `required_context.unavailable`과 범위별 `unavailable`을 확인해 사용자에게 알린다. 원인을 해결하고 동기화한 뒤 필요한 조회가 모두 성공하면 재개한다.

필수 컨텍스트는 최대 8개, 합계 8,000자까지 원문을 제공한다. 한도 초과나 오류가 있는 문서는 `unavailable`에 표시하며 원문을 임의로 자르지 않는다. MCP의 일반 검색 결과에서는 필수 컨텍스트를 별도로 제외해 중복 전송을 줄인다. GUI와 CLI의 일반 검색 동작은 유지된다.

MCP 서버 컨텍스트는 매 프로젝트 작업에서 필수 컨텍스트를 확인하도록 요청한다. AI 클라이언트가 MCP를 호출하지 않는 경우까지 강제할 수는 없다. 앱을 완전히 재시작한 뒤 지원 클라이언트에서 도구 목록을 새로 고치거나 필요 시 기존 연결을 재등록한다.

## 외부에서 사용하기

1. https://dashboard.ngrok.com 에서 본인의 할당된 개발 도메인과 Authtoken을 확인한다. 별도 ngrok CLI가 필요 없다. 같은 도메인을 쓰는 다른 터널은 먼저 종료한다. SDK 기본 URL과 입력 주소가 다르면 연결을 거절한다.
2. https://github.com/settings/applications/new 에서 개인 GitHub OAuth App을 만든다. 이름은 HyojaRAG, Homepage URL은 https://할당된도메인, Authorization callback URL은 https://할당된도메인/auth/callback 으로 지정한다. Generate a new client secret을 누른다. 저장소 접근용 PAT가 아니다.
3. GUI에서 원격 설정을 연다. 도메인 주소는 https://부터 입력하되 /mcp 없이 입력한다. ngrok Authtoken, 허용할 본인의 개인 GitHub 로그인명(조직명 제외), OAuth App의 Client ID와 Client Secret을 입력하고 저장한다. 인증값을 채팅, 커밋, 캡처에 포함하지 않는다. 팀원은 각각 본인의 도메인과 앱을 사용한다.
4. ngrok 시작을 누른다. 별도 포트에서 인증을 요구하는 MCP 서버가 열린다. 로컬 MCP를 켤 필요가 없다. 원격 주소 복사를 누른다.
5. ChatGPT 플러그인 → 추가 → 사용자 지정 MCP 서버 추가에서 이름 HyojaRAG, 서버 URL에 복사한 https://할당된도메인/mcp, 인증 OAuth를 선택한다. GitHub 앱 비밀값을 ChatGPT 고급 OAuth 설정에 넣지 않는다. 자동 등록을 지원하는 클라이언트에서 연결하고 GitHub 로그인 및 권한을 확인한다. 계정 정책 또는 OAuth 클라이언트 호환성에 따라 등록이 거절될 수 있다. 인증 없음으로 우회하지 않는다.
6. 새 대화에서 플러그인을 선택하고 “HyojaRAG의 문서 목록을 조회하고 첫 문서의 원문과 경로를 알려줘”라고 요청한다. 다른 원격 MCP 서비스도 OAuth와 클라이언트 등록 지원이 필요하다.
7. 사용 후 ngrok 중지를 누른다. GUI를 닫으면 두 서버도 종료된다. 다시 실행해도 자동 공개하지 않는다.

## 데이터와 제한

- 로그인한 GitHub 계정명이 설정과 일치할 때만 원격 도구를 실행한다. GitHub 이름 변경 시 설정을 갱신한다. 로그인명 재사용 위험을 피하려면 기존 터널과 앱도 폐기한다.
- 터널과 OAuth 인증을 거쳐 요청과 결과는 외부 서비스로 전달된다. 민감한 자료를 인덱싱하지 않는다. 앱이 저장하는 원격 설정은 OS 자격 증명 저장소에 있다. 삭제 버튼은 앱 설정만 지운다. OAuth 승인과 토큰은 각 서비스에서 별도 해제한다.
- 각 서버당 분당 HTTP 요청 120개, 동시 도구 호출 2개로 제한한다. 전체 파일은 인덱싱한 커밋에서만 읽으며 4MB 이하, 호출당 1만 자다. 목록은 50개, 검색은 최대 8건이다.
- 기존 DB 작업 경로의 mcp-access.log에 시각, 로컬/원격, 도구 유형과 성공 여부만 기록한다. 원격 URL 표시는 시작 시점 정보다. 이후 네트워크가 끊기면 중지 후 다시 시작한다.
- ngrok 연결이 실패하면 주소와 토큰, 기존 터널, 네트워크를 확인한다. 인증 후 거부되면 개인 로그인명과 GitHub 계정을 확인한다. 로컬에서만 실패하면 8765 포트 사용 여부를 확인한다.
- GUI 의존성 설치 후 bash run.sh --test 또는 .\run.cmd --test로 기존 테스트와 접근 제한 테스트를 확인한다. 실서비스 OAuth는 수동으로 확인해야 한다.
