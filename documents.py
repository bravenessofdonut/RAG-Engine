import os
from pathlib import Path
import subprocess
from markdown_it import MarkdownIt

URL = "https://github.com/bravenessofdonut/HyojaRAG.git"


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                          timeout=90).stdout.decode("utf-8", "replace").strip()


def sync(folder, url=URL):
    if not folder.exists():
        git(folder.parent, "clone", "--single-branch", "--branch", "main", url, folder.name)
    else:
        if not (folder / ".git").is_dir() or git(folder, "remote", "get-url", "origin") != url:
            raise ValueError("저장소 경로나 origin이 다릅니다. 기존 폴더를 보존합니다.")
        if git(folder, "branch", "--show-current") != "main" or git(folder, "status", "--porcelain"):
            raise ValueError("main 브랜치와 로컬 변경 사항을 확인해 주세요.")
        git(folder, "fetch", "origin", "main")
        git(folder, "merge", "--ff-only", "FETCH_HEAD")
        if git(folder, "rev-parse", "HEAD") != git(folder, "rev-parse", "FETCH_HEAD"):
            raise ValueError("로컬 전용 커밋이 있어 동기화를 중단합니다.")
    return git(folder, "rev-parse", "HEAD")


def documents(folder):
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    for base, dirs, files in os.walk(folder, onerror=raise_error):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            path = Path(base) / name
            if name.startswith(".") or name.lower() == "readme.md" or path.suffix.lower() != ".md":
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
                continue
            yield path.relative_to(folder).as_posix(), path.read_text(encoding="utf-8-sig")


def raise_error(error):
    raise error


def chunks(path, text, tokenizer):
    lines = text.splitlines(keepends=True)
    stack, sections = [], [(0, "", 0)]
    for token in MarkdownIt().parse(text):
        if token.type == "heading_open" and token.level == 0:
            level = int(token.tag[1:])
            start, end = token.map
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, lines[start].strip().strip("# ")))
            sections.append((start, " > ".join(title for _, title in stack), end))
    for i, (start, title, content_start) in enumerate(sections):
        end = sections[i+1][0] if i+1 < len(sections) else len(lines)
        if not "".join(lines[content_start:end]).strip():
            continue
        body = "".join(lines[start:end]).strip()
        if not body:
            continue
        prefix = "passage: " + path + " " + title
        if len(tokenizer.encode(prefix).ids) > 96:
            prefix = "passage: "
        offsets = tokenizer.encode(body, add_special_tokens=False).offsets
        for j in range(0, len(offsets), 336):
            left = offsets[j][0] if j else 0
            right = offsets[j+368][0] if j+368 < len(offsets) else len(body)
            excerpt = body[left:right].strip()
            if excerpt:
                yield title, excerpt, prefix + "\n" + excerpt
            if right == len(body):
                break
