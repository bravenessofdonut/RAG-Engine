import argparse
import os
from pathlib import Path
import subprocess
import sys

from filelock import FileLock, Timeout
from documents import sync
from project_target import data_root
from encoder import Encoder
from engine import Engine


def default_home():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "HyojaRAG"
    return Path.home() / "Library/Application Support/HyojaRAG"


def run(args):
    base = args.home.expanduser().resolve()
    home = base / "demo" if args.demo else data_root(base) / "main"
    home.mkdir(parents=True, exist_ok=True)
    with FileLock(str(home / "write.lock"), timeout=0):
        source, commit = None, None
        if args.demo:
            source = Path(__file__).resolve().parent / "tests/fixtures"
            commit = "demo"
        elif not args.offline:
            try:
                source = home / "repository"
                commit = sync(source)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                source = None
                print(f"동기화 실패 · 이전 DB 사용 시도 ({error})", file=sys.stderr)
                if not (home / "index.json").exists():
                    raise
        with FileLock(str(base / "model.lock"), timeout=600):
            encoder = Encoder(base / "models", offline=args.offline)
        engine = Engine(home, encoder)
        try:
            if source is not None:
                changed, removed = engine.index(source, commit)
                print(f"신규·수정 {changed}개 / 삭제 {removed}개")
            total = len(engine.active())
            print(f"{home} | {engine.state['commit'][:12]} | 청크 {total}개")
            if not total:
                print("검색할 문서가 없습니다. --demo로 샘플 문서를 사용해 보세요.")
                return
            while True:
                question = args.query if args.query is not None else input("질문 (종료 /q)> ")
                if question.strip() == "/q":
                    break
                for i, hit in enumerate(engine.search(question, args.top), 1):
                    cosine = hit["cosine"]
                    value = f"{cosine:.3f}" if cosine is not None else "키워드 후보"
                    print(f"\n[{i}] {hit['path']} · {hit['title']} | 코사인 {value}")
                    print(hit["text"])
                if args.query is not None:
                    break
        finally:
            engine.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HyojaRAG 문서 검색")
    parser.add_argument("--demo", action="store_true", help="내장 예제 사용")
    parser.add_argument("--offline", action="store_true", help="네트워크 없이 기존 모델과 DB 사용")
    parser.add_argument("--home", type=Path, default=default_home())
    parser.add_argument("--query", help="한 번만 검색")
    parser.add_argument("--top", type=int, choices=range(1, 21), default=3)
    try:
        run(parser.parse_args())
    except (KeyboardInterrupt, EOFError):
        pass
    except Timeout:
        sys.exit("다른 프로세스가 사용 중입니다. 기존 창을 종료한 뒤 다시 시도하세요.")
    except Exception as error:
        sys.exit(f"{type(error).__name__}: {error}")
