"""Per-repository opt-in selections. Markdown stays in the indexed Git revision."""
import json
import os
import re
import subprocess
import tempfile

from policy import PERSONAL


def account():
    login = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"],
        timeout=10, stderr=subprocess.DEVNULL, text=True).strip().lower()
    if not re.fullmatch("[a-z0-9-]{1,39}", login):
        raise ValueError("GitHub 계정 확인 실패")
    return login


def settings(repo):
    path = repo.parent / "personal.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"local": "", "users": {}}
    if not isinstance(data, dict) or not isinstance(data.get("users"), dict) or not isinstance(data.get("local"), str):
        raise ValueError("개인 설정 형식 오류")
    return data


def save(repo, login, selected, local):
    data = settings(repo)
    if local:
        data["local"] = login
    data["users"][login] = selected
    with tempfile.NamedTemporaryFile("w", dir=repo.parent, encoding="utf-8", delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(f.name, repo.parent / "personal.json")


def selected_paths(repo, login, folders):
    data = settings(repo)
    owner = data["local"] if login is None else login.casefold()
    selected = data["users"].get(owner, [])
    if selected == []:
        return []
    if not re.fullmatch("[a-z0-9-]{1,39}", owner) or not isinstance(selected, list):
        raise ValueError("개인 설정 오류")
    prefix = PERSONAL + owner + "/"
    paths = []
    for path in selected:
        if not isinstance(path, str) or not path.startswith(prefix) or not path.endswith(".md"):
            raise ValueError("개인 컨텍스트 소유자 확인 필요")
        scope = path[len(prefix):].rpartition("/")[0]
        if scope == "항상" or any(f == scope or f.startswith(scope + "/") for f in folders):
            paths.append(path)
    return paths


def attach(context, revision, login, folders):
    try:
        selected = selected_paths(revision.repo, login, folders)
    except (OSError, ValueError):
        context["unavailable"].append({"path": "personal.json", "reason": "personal_settings_invalid"})
        context["status"] = "incomplete"
        return
    remaining = 8000
    for i, path in enumerate(selected):
        context["paths"].append(path)
        try:
            if i >= 8:
                raise ValueError()
            text = revision.text(path, max_bytes=32003)
            if not text.strip() or len(text) > remaining:
                raise ValueError()
        except (OSError, ValueError, subprocess.SubprocessError):
            context["unavailable"].append({"path": path, "reason": "personal_context_unavailable"})
            context["status"] = "incomplete"
            continue
        remaining -= len(text)
        context["documents"].append({"path": path, "text": text, "personal": True})
