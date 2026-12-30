# HyojaRAG Engine

효자손 프로젝트의 개발 문서를 검색하기 위한 로컬 RAG 엔진이다. 팀 문서는 GitHub에서 Markdown으로 관리하고, 각 팀원의 PC에 문서와 벡터 인덱스를 저장한다. 데스크톱 앱에서 직접 검색하거나 MCP를 연결해 ChatGPT 등의 AI가 프로젝트 문서를 참고할 수 있다.

- 문서 저장소: [HyojaRAG](https://github.com/bravenessofdonut/HyojaRAG)
- 엔진 저장소: [RAG-Engine](https://github.com/bravenessofdonut/RAG-Engine)

## Architecture

```mermaid
flowchart TD
    GitHub["GitHub · HyojaRAG"]
    Web["웹 AI · ChatGPT"]
    Client["로컬 MCP 클라이언트"]
    Tunnel["ngrok · HTTPS"]

    subgraph PC["팀원 PC · macOS / Windows"]
        Repo["로컬 Markdown 문서"]
        GUI["데스크톱 앱 / CLI"]
        Remote["원격 MCP · GitHub OAuth"]
        Local["로컬 MCP"]
        Engine["RAG Engine"]
        Embed["E5 임베딩 모델 · ONNX Runtime"]
        DB[("Qdrant Local")]

        Repo --> Engine
        GUI <--> Engine
        Remote <--> Engine
        Local <--> Engine
        Engine <--> Embed
        Engine <--> DB
    end

    GitHub -->|Git 동기화| Repo
    Web <-->|MCP| Tunnel
    Tunnel <--> Remote
    Client <-->|MCP| Local
```

GitHub를 문서의 원본 저장소로 사용한다. 임베딩과 검색은 각 PC에서 수행하며, 별도의 백엔드 서버나 벡터 DB 서버를 운영할 필요가 없다. 웹 AI를 사용할 때는 ngrok을 통해 로컬 MCP 서버에 연결한다. 답변 생성은 연결된 AI가 담당한다.

### 문서 동기화

```mermaid
flowchart TD
    Start["앱 실행 / 문서 동기화"] --> Git["Git clone 또는 fast-forward 갱신"]
    Git --> Check["파일 경로·해시·인덱스 버전 비교"]
    Check -->|신규·수정| Chunk["Markdown 제목 단위 분할 및 토큰 청킹"]
    Chunk --> Emb["E5 임베딩 · 384차원"]
    Emb --> Upsert["Qdrant에 벡터와 원문 저장"]
    Check -->|변경 없음| Reuse["기존 벡터 재사용"]
    Upsert --> Index["index.json 갱신"]
    Reuse --> Index
    Index --> Clean["삭제·교체된 벡터 정리"]
```

최초 실행 시 문서 저장소를 복제하고 검색 인덱스를 생성한다. 이후에는 파일의 내용 해시와 인덱스 버전을 확인해 변경된 문서만 다시 임베딩한다. Git 동기화에 실패하면 기존 정상 인덱스로 검색할 수 있다.

### 검색

```mermaid
flowchart TD
    Query["자연어 질문"] --> Encode["E5 쿼리 임베딩"]
    Query --> Keywords["파일 경로·제목·본문 키워드 검색"]
    Encode --> Vector["Qdrant 코사인 유사도 검색"]
    Vector --> Rank["순위 결합 · RRF"]
    Keywords --> Rank
    Rank --> Result["문서별 상위 청크 반환"]
```

Markdown의 제목 구조를 유지하면서 본문을 최대 368토큰 단위로 분할한다. 청크 간에는 32토큰이 겹치도록 구성한다. 다국어 E5 모델을 사용해 문서와 질문을 같은 벡터 공간에 표현한다.

의미 검색 결과와 키워드 검색 결과는 Reciprocal Rank Fusion(RRF)으로 결합한다. 같은 키워드가 반복 등장해도 키워드 가중치가 증가하지 않으며, 파일별로 가장 높은 순위의 청크를 반환한다. MCP 응답에는 원문, 문서 경로, Git 커밋 정보가 포함된다.

## Tech Stack

| 구성 | 기술 |
| --- | --- |
| Language | Python 3.12 |
| Document storage | Git, GitHub, Markdown |
| Embedding | multilingual-e5-small, ONNX Runtime |
| Vector database | Qdrant Local |
| Retrieval | Cosine similarity, keyword matching, RRF |
| Desktop | PySide6 |
| MCP | FastMCP, Streamable HTTP |
| Remote access | ngrok, GitHub OAuth |

## Getting Started

Python 3.12와 Git을 설치한 후 엔진 저장소를 내려받는다.

```bash
git clone https://github.com/bravenessofdonut/RAG-Engine.git
cd RAG-Engine
```

### macOS

```bash
bash run.sh --gui
```

또는 `HyojaRAG.command`를 실행한다. 바탕화면 바로가기는 `python3.12 shortcut.py`로 생성할 수 있다.

### Windows

```powershell
.\run.cmd --gui
```

또는 `HyojaRAG.cmd`를 실행한다. 바탕화면 바로가기는 `py -3.12 shortcut.py`로 생성할 수 있다. Windows의 ngrok 자동 설치는 x64 환경을 대상으로 한다.

앱이 실행되면 문서 동기화가 시작된다. 완료 후 질문을 입력하면 관련 문서의 경로와 본문을 확인할 수 있다. 바로가기 설치는 [SHORTCUT.md](SHORTCUT.md)를 참고한다.

## MCP

| 연결 | 주소 | 인증 |
| --- | --- | --- |
| 로컬 MCP | `http://127.0.0.1:8765/mcp` | 없음 (동일 PC에서만 사용) |
| 원격 MCP | `https://<ngrok-domain>/mcp` | GitHub OAuth |

원격 연결은 데스크톱 앱의 **원격 설정**에서 ngrok과 GitHub OAuth 정보를 등록한 후 **ngrok 시작**으로 연다. 복사한 주소를 원격 MCP를 지원하는 AI 서비스에 등록한다.

| Tool | 기능 |
| --- | --- |
| `get_required_context` | 필수 프로젝트 지침 조회 |
| `search_knowledge` | 자연어로 관련 문서 검색 및 필수 지침 반환 |
| `list_documents` | 인덱싱된 문서 목록 조회 |
| `get_document` | 문서 경로를 지정해 원문 조회 |

`필수지침/`의 마크다운은 검색 순위와 관계없이 모든 MCP 조회 응답의 `required_context`에 포함된다. 지침과 검색 결과는 같은 인덱스 커밋을 기준으로 반환한다. AI 클라이언트 자체의 도구 호출을 강제할 수는 없다.

MCP 도구는 읽기 전용으로 제공된다. 원격 요청은 설정한 GitHub 계정에만 허용하며, 자격 증명은 OS의 자격 증명 저장소에 보관한다. 프로그램과 터널이 실행 중일 때 외부에서 접속할 수 있다.

서비스별 연결 방법과 인증 설정은 [MCP.md](MCP.md)를 참고한다.

## Document Management

문서를 추가하거나 수정할 때는 [HyojaRAG 문서 저장소](https://github.com/bravenessofdonut/HyojaRAG)에 UTF-8 Markdown 파일을 커밋하고 push한다. 팀원은 데스크톱 앱의 **문서 동기화** 버튼을 눌러 최신 내용을 반영한다.

로컬 데이터는 다음 위치에 저장한다.

| OS | 경로 |
| --- | --- |
| macOS | `~/Library/Application Support/HyojaRAG` |
| Windows | `%LOCALAPPDATA%\HyojaRAG` |

- `main/repository/` — 문서 저장소의 로컬 복제본
- `main/vectors/` — Qdrant 벡터 DB
- `main/index.json` — 문서 해시, 청크 ID, 커밋 정보
- `models/` — 로컬 임베딩 모델

## Repository Structure

```text
RAG-Engine/
├── documents.py     # Git 동기화, Markdown 파싱 및 청킹
├── encoder.py       # E5 임베딩
├── engine.py        # 벡터 인덱싱 및 검색
├── rag.py           # CLI
├── desktop.py       # 데스크톱 검색 UI
├── mcp_bridge.py    # MCP 서버 및 도구
├── connections.py   # 로컬·원격 연결 관리
├── shortcut.py      # OS별 바탕화면 바로가기
├── tests/           # 테스트 및 예제 문서
├── MCP.md
└── SHORTCUT.md
```

## CLI

GUI를 종료한 상태에서 실행한다.

| 기능 | macOS | Windows |
| --- | --- | --- |
| 문서 검색 | `bash run.sh` | `.\run.cmd` |
| 예제 문서 검색 | `bash run.sh --demo` | `.\run.cmd --demo` |
| 오프라인 검색 | `bash run.sh --offline` | `.\run.cmd --offline` |
| 테스트 | `bash run.sh --test` | `.\run.cmd --test` |

검색 세션은 `/q`로 종료한다.

## 구현 현황

macOS 데스크톱 앱과 ngrok을 통한 ChatGPT 원격 MCP 연결, 문서 목록 조회 및 자연어 검색을 확인했다. Windows 환경과 다른 AI 클라이언트의 호환성, 검색 품질 평가는 추가 검증이 필요하다.
