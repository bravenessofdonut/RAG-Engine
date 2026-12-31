"""Shared HyojaRAG document contract v1. Paths are always Git paths."""
import re
import subprocess
import unicodedata
from functools import lru_cache

CATEGORIES = ("개발", "기획", "회의록", "아키텍처", "요구사항", "의사결정", "운영")
CORE = "필수지침/프로젝트-공통-지침.md"
MANUAL = "문서관리/문서-관리-규칙.md"
ARCH = "개발/아키텍처"
REQUEST_RULES = ("문서관리/문방사우-요청-규칙.md", "문서관리/문서-수정-규칙.md",
                 "문서관리/문방사우-문서-규격.md", "AGENTS.md")


def nested_arch(paths):
    return ARCH+"/"+CATEGORY in paths or ARCH+"/"+RULE in paths


def categories(paths):
    return tuple(ARCH if c=="아키텍처" and nested_arch(paths) else c for c in CATEGORIES)


def destination(paths, category, module=""):
    if category=="아키텍처" and ARCH in categories(paths):
        category=ARCH
    if category not in categories(paths) or (module and category!="개발"):
        raise ValueError("분류 또는 모듈 확인 필요")
    return module_path(module) if module else category


META = re.compile(r"\A---\nschema_version: (\d+)\nrules_revision: ([a-f0-9]{40})\n---\n")
RULE = "세부-규칙.md"
CATEGORY = "카테고리-지침.md"


def norm(s):
    return unicodedata.normalize("NFC", s)


def module_path(module):
    pieces = module.strip(":").replace(":", "/").split("/")
    if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", p) for p in pieces):
        raise ValueError("모듈 식별자를 확인하세요")
    return "개발/모듈/" + "/".join(pieces)


def protected(path):
    return (path.split("/")[0] not in CATEGORIES or
            path.split("/")[-1].casefold() in {RULE, CATEGORY, "readme.md", "agents.md", "버전-기록.md"})


def scope(paths, folder):
    cat = folder.split("/")[0]
    required = {CORE, MANUAL}
    required.update(p for p in paths if p.startswith("필수지침/") and p.endswith(".md"))
    if cat=="개발" and (nested_arch(paths) or folder==ARCH or folder.startswith(ARCH+"/")):
        required.update({ARCH+"/"+CATEGORY, ARCH+"/"+RULE})
    if cat in CATEGORIES:
        required.add(cat + "/" + CATEGORY)
        if "문서관리/" + cat + ".md" in paths:
            required.add("문서관리/" + cat + ".md")
    parts = folder.split("/")
    for i in range(1, len(parts)+1):
        path = "/".join(parts[:i]) + "/" + RULE
        if path in paths:
            required.add(path)
    if folder.startswith("개발/모듈/"):
        required.add(folder + "/" + RULE)
    return required


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, timeout=45,
        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


@lru_cache(maxsize=64)
def tree(repo, sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("commit")
    files = {}
    for row in git(repo, "ls-tree", "-rz", sha).split(b"\0"):
        if not row:
            continue
        meta, name = row.decode().split("\t", 1)
        mode, _, blob = meta.split()
        if mode in ("100644", "100755"):
            path = norm(name)
            if path in files:
                raise ValueError("중복된 경로")
            files[path] = blob
    return files


def status(repo, sha, path, body):
    match = META.match(body.replace("\r\n","\n"))
    if not match:
        return "관리 문서" if protected(path) else "기준 미등록"
    if match[1] != "1":
        return "양식 확인"
    try:
        old, new = tree(repo, match[2]), tree(repo, sha)
        folder = path.rpartition("/")[0]
        prior_folder = "아키텍처" if folder==ARCH and not nested_arch(old) else folder
        before, now = scope(old, prior_folder), scope(new, folder)
        if prior_folder!=folder:
            return "재검토 필요"
        if not before <= old.keys() or not now <= new.keys():
            return "확인 불가"
        if before != now or any(old[p] != new[p] for p in now):
            return "재검토 필요"
        return "적용 규칙 동일"
    except (OSError, ValueError, subprocess.SubprocessError):
        return "확인 불가"
