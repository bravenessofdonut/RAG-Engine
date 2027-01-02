import json
from types import SimpleNamespace

import pytest
import personal
import policy
from layout import Index
from mcp_bridge import IndexedRevision, read


@pytest.fixture
def project(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    names = Index.fromkeys([
        policy.CORE, policy.MANUAL, "개발/카테고리-지침.md", "기획/카테고리-지침.md",
        "기획/요구사항/카테고리-지침.md", "개발/모듈/app/세부-규칙.md",
        "기획/요구사항/가격.md", "개발/세부-규칙.md",
    ], "blob")
    names.layout = dict(categories=["개발", "기획", "기획/요구사항"], include={})
    names.requirements = {"개발": ["개발/세부-규칙.md"]}
    alice = ".개인컨텍스트/alice/항상/기본.md"
    bob = ".개인컨텍스트/bob/개발/개발.md"
    personal.save(repo, "alice", [alice], True)
    personal.save(repo, "bob", [bob], False)
    contents = set(names) | {alice, bob}

    def blob(self, path, max_bytes):
        if path not in contents:
            raise ValueError()
        return "본문 " + path

    def search(query, limit, *, exclude_paths):
        assert query == "가격" and limit == 5
        assert set(exclude_paths) == set(names) - {"기획/요구사항/가격.md"}
        return [{"path": "기획/요구사항/가격.md", "text": "본문"}]

    monkeypatch.setattr(policy, "tree", lambda *args: names)
    monkeypatch.setattr(IndexedRevision, "text", blob)
    db = SimpleNamespace(state=dict(commit="b"*40, files=names), search=search)
    return db, repo, contents


def work(db, repo, **kwargs):
    return read(db, repo, "work", ("가격", ["개발", "기획/요구사항"], ["app"]), **kwargs)


def test_work_scopes_and_profiles(project):
    db, repo, _ = project
    result = work(db, repo)
    assert result["status"] == "ready"
    assert len(result["contexts"]) == 6
    assert result["results"][0]["path"] == "기획/요구사항/가격.md"
    assert "alice" in json.dumps(result) and "bob" not in json.dumps(result)
    remote = work(db, repo, login="BOB")
    assert "bob" in json.dumps(remote) and "alice" not in json.dumps(remote)
    assert "bob" not in json.dumps(read(db, repo, "context", login="bob"))
    assert "alice" not in json.dumps(work(db, repo, login="newuser"))
    personal.save(repo, "alice", [], True)
    assert "alice" not in json.dumps(work(db, repo))


def test_removed_declaration_target_blocks_search(project):
    db, repo, _ = project
    del db.state["files"]["개발/세부-규칙.md"]
    result = work(db, repo)
    assert result["blocked"] and result["unavailable"] == ["개발/세부-규칙.md"]
    assert "results" not in result


def test_missing_personal_context_blocks_only_owner(project):
    db, repo, contents = project
    contents.remove(".개인컨텍스트/alice/항상/기본.md")
    assert work(db, repo)["blocked"]
    assert work(db, repo, login="bob")["status"] == "ready"


def test_invalid_paths_rejected(project):
    db, repo, _ = project
    with pytest.raises(ValueError):
        policy.validate_requirements(db.state["files"], {"개발": ["../secret.md"]})
    personal.save(repo, "alice", [".개인컨텍스트/bob/개발/개발.md"], True)
    assert work(db, repo)["blocked"]


def test_general_queries_only_attach_always_enabled_personal_documents(project):
    db, repo, _ = project
    for action in ("context", "list"):
        result = read(db, repo, action)
        docs = result["required_context"]["documents"]
        assert [d["path"] for d in docs if d.get("personal")] == [".개인컨텍스트/alice/항상/기본.md"]
        assert not any(path.startswith(policy.PERSONAL) for path in result.get("paths", []))
    with pytest.raises(ValueError):
        read(db, repo, "get", ".개인컨텍스트/bob/개발/개발.md")


def test_merged_context_and_missing_child(project):
    db, repo, contents = project
    files = db.state["files"]
    for folder in ("개발", "기획", "기획/요구사항"):
        rule = folder + "/" + policy.RULE
        files[rule] = files.pop(folder + "/" + policy.CATEGORY)
        contents.add(rule)
    files.layout["include"] = {"개발": ["기획/요구사항"]}
    result = work(db, repo)
    assert result["status"] == "ready"
    paths = [x["path"] for x in result["contexts"]]
    assert paths.count(rule) == 1
    assert not any(p.endswith(policy.CATEGORY) for p in paths)
    del files[rule]
    result = work(db, repo)
    assert result["blocked"] and result["unavailable"] == [rule]
