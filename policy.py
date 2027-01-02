"""Shared HyojaRAG document contract v1. Paths are always Git paths."""
import json
import re
from layout import CONFIG, Index, decode_layout, under
import subprocess
import unicodedata
from functools import lru_cache

CATEGORIES = ("개발", "기획", "회의록", "아키텍처", "요구사항", "의사결정", "운영")
CORE = "필수지침/프로젝트-공통-지침.md"
MANUAL = "문서관리/문서-관리-규칙.md"
ARCH = "개발/아키텍처"
REQUIREMENTS = "기획/요구사항"
DECISIONS = "회의록/의사결정"
NESTED_CATEGORIES = {
    "아키텍처": ARCH,
    "요구사항": REQUIREMENTS,
    "의사결정": DECISIONS,
}
REQUEST_RULES = ("문서관리/문방사우-요청-규칙.md", "문서관리/문서-수정-규칙.md",
                 "문서관리/문방사우-문서-규격.md", "AGENTS.md")


def nested_category(paths, folder):
    return folder+"/"+CATEGORY in paths or folder+"/"+RULE in paths


def nested_arch(paths):
    return nested_category(paths, ARCH)


def categories(paths):
    if getattr(paths,"layout",None):
        return tuple(paths.layout["categories"])
    return tuple(NESTED_CATEGORIES[c]
                 if c in NESTED_CATEGORIES and nested_category(paths, NESTED_CATEGORIES[c])
                 else c for c in CATEGORIES)


def destination(paths, category, module=""):
    if getattr(paths,"layout",None):
        cats = categories(paths)
        if category not in cats:
            matches = [x for x in cats if x.split("/")[-1]==category]
            if len(matches)!=1:
                raise ValueError("분류 경로를 다시 확인하세요")
            category=matches[0]
        if module and category!="개발":
            raise ValueError("모듈은 개발 분류만 지원합니다")
        return module_path(module) if module else category
    nested = NESTED_CATEGORIES.get(category)
    if nested and nested_category(paths, nested):
        category = nested
    if category not in categories(paths) or (module and category!="개발"):
        raise ValueError("분류 또는 모듈 확인 필요")
    return module_path(module) if module else category


def dated_category(folder, paths=None):
    if getattr(paths,"layout",None):
        return folder in paths.layout["dated"]
    return folder in ("회의록", "의사결정", DECISIONS)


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


def protected(path, paths=None):
    if getattr(paths,"layout",None):
        return (not any(under(path,c) for c in categories(paths)) or
                path.split("/")[-1].casefold() in {RULE,CATEGORY,"readme.md","agents.md","버전-기록.md"})
    return (path.split("/")[0] not in CATEGORIES or
            path.split("/")[-1].casefold() in {RULE, CATEGORY, "readme.md", "agents.md", "버전-기록.md"})


DECLARATIONS = "문서관리/필수-컨텍스트.json"
PERSONAL = ".개인컨텍스트/"


def validate_requirements(paths, data):
    if not isinstance(data, dict):
        raise ValueError("필수 컨텍스트 선언 형식 오류")
    for folder, documents in data.items():
        if folder not in categories(paths) and not re.fullmatch(r"개발/모듈(/[a-zA-Z0-9_-]+)+", folder):
            raise ValueError("등록되지 않은 컨텍스트 범위")
        if not isinstance(documents, list) or not documents or len(documents) > 80:
            raise ValueError("필수 컨텍스트 경로 목록 오류")
        for path in documents:
            if not isinstance(path, str) or not re.fullmatch(r"[가-힣A-Za-z0-9_-]+(/[가-힣A-Za-z0-9_-]+)+\.md", path):
                raise ValueError("필수 컨텍스트 경로 오류")
    return data


def category_context(paths, folder):
    # While migrating, keep both documents when both exist.
    legacy = folder + "/" + CATEGORY
    rule = folder + "/" + RULE
    if legacy not in paths:
        return {rule}
    return {legacy, rule} if rule in paths else {legacy}


def scope(paths, folder):
    cat = folder.split("/")[0]
    required = {CORE, MANUAL}
    for root, documents in getattr(paths, "requirements", {}).items():
        if under(folder, root):
            required.update(documents)
    required.update(p for p in paths if p.startswith("필수지침/") and p.endswith(".md"))
    if getattr(paths,"layout",None):
        roots = [c for c in categories(paths) if under(folder,c)]
        if not roots and not protected(folder+"/문서.md"):
            raise ValueError("분류 미등록")
        for c in roots:
            required.update(category_context(paths, c))
            extra = "문서관리/"+c.split("/")[-1]+".md"
            if extra in paths:
                required.add(extra)
            for shared in paths.layout["include"].get(c,[]):
                required.update(getattr(paths, "requirements", {}).get(shared, []))
                required.update(category_context(paths, shared))
                required.add(shared+"/"+RULE)
        parts = folder.split("/")
        for i in range(1,len(parts)+1):
            rule = "/".join(parts[:i])+"/"+RULE
            if rule in paths:
                required.add(rule)
        if folder.startswith("개발/모듈/"):
            required.add(folder+"/"+RULE)
        return required
    if cat=="개발" and (nested_arch(paths) or folder==ARCH or folder.startswith(ARCH+"/")):
        required.update(category_context(paths, ARCH))
        required.add(ARCH+"/"+RULE)
    if cat in CATEGORIES:
        required.update(category_context(paths, cat))
        if "문서관리/" + cat + ".md" in paths:
            required.add("문서관리/" + cat + ".md")
    # A registered subcategory inherits its parent category and its own guide.
    for legacy, nested in NESTED_CATEGORIES.items():
        if nested == ARCH:
            continue
        if folder == nested or folder.startswith(nested+"/"):
            required.update(category_context(paths, nested))
            extra = "문서관리/"+legacy+".md"
            if extra in paths:
                required.add(extra)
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
    files = Index()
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
    if CONFIG in files:
        if int(git(repo,"cat-file","-s",files[CONFIG]))>64000:
            raise ValueError("분류 설정 크기 초과")
        files.layout=decode_layout(git(repo,"cat-file","blob",files[CONFIG]))
    if DECLARATIONS in files:
        blob = files[DECLARATIONS]
        if int(git(repo, "cat-file", "-s", blob)) > 64000:
            raise ValueError("필수 컨텍스트 선언 크기 초과")
        files.requirements = validate_requirements(files, json.loads(git(repo, "cat-file", "blob", blob)))
    return files


def status(repo, sha, path, body):
    match = META.match(body.replace("\r\n","\n"))
    if not match:
        return "관리 문서" if protected(path,tree(repo,sha)) else "기준 미등록"
    if match[1] != "1":
        return "양식 확인"
    try:
        old, new = tree(repo, match[2]), tree(repo, sha)
        folder = path.rpartition("/")[0]
        if getattr(new,"layout",None) and not any(under(folder,c) for c in categories(new)):
            return "분류 확인"
        prior_folder = folder
        for legacy, nested in NESTED_CATEGORIES.items():
            if (folder == nested or folder.startswith(nested+"/")) and not nested_category(old, nested):
                prior_folder = legacy + folder[len(nested):]
                break
        before, now = scope(old, prior_folder), scope(new, folder)
        if prior_folder!=folder:
            return "재검토 필요"
        if not before <= old.keys() or not now <= new.keys():
            return "확인 불가"
        if before != now or any(old[p] != new[p] for p in now):
            return "재검토 필요"
        return "적용 컨텍스트 동일"
    except (OSError, ValueError, subprocess.SubprocessError):
        return "확인 불가"
