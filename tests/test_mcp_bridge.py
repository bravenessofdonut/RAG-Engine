"""Install desktop.txt before running bridge tests."""
import asyncio
from types import SimpleNamespace
import subprocess
import unicodedata

import pytest
pytest.importorskip("fastmcp")
from mcp_bridge import Guard, IndexedRevision, REQUIRED_CORE, read


def test_reject_unindexed_path(tmp_path):
    db = SimpleNamespace(state={"files": {"one.md": {}}, "commit": "a" * 40})
    listing = read(db, tmp_path, "list")
    assert listing["paths"] == ["one.md"]
    assert listing["required_context"]["status"] == "missing"
    for name in ("../one.md", ".env", "C:/Windows/system.ini", "/etc/passwd"):
        with pytest.raises(ValueError):
            read(db, tmp_path, "get", name)
    with pytest.raises(ValueError):
        read(db, tmp_path, "search", "test", limit=100)


def test_guard():
    async def send(message):
        if message["type"] == "http.response.start":
            results.append(message["status"])

    async def app(scope, receive, send):
        results.append(200)

    results = []
    guard = Guard(app, "127.0.0.1:8765", False, ticket=None)
    host = (b"host", b"127.0.0.1:8765")
    for headers in ([host], [host, (b"origin", b"https://example.org")], [(b"host", b"other")]):
        asyncio.run(guard({"type": "http", "headers": headers}, None, send))
    assert results == [200, 403, 403]


def test_local_app(tmp_path):
    from mcp_bridge import application
    assert application(None, None, tmp_path).remote is False


def test_required_context_uses_indexed_revision_and_unicode_paths(tmp_path):
    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=tmp_path)

    git("init", "-b", "main")
    policy = tmp_path / REQUIRED_CORE
    policy.parent.mkdir()
    policy.write_text("# 기본 지침\n확정된 자료를 확인한다.", encoding="utf-8", newline="\n")
    extra_name = "필수지침/추가-지침.md"
    (tmp_path / extra_name).write_text("추가 지침", encoding="utf-8")
    doc_name = "문서관리/운영.md"
    doc = tmp_path / doc_name
    doc.parent.mkdir()
    doc.write_text("저장소에 기록된 내용", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "indexed")
    commit = git("rev-parse", "HEAD").decode().strip()
    policy.write_text("미커밋 변경", encoding="utf-8")
    doc.write_text("미커밋 변경", encoding="utf-8")

    # Simulate filenames returned in decomposed Unicode by a checkout.
    indexed = {unicodedata.normalize("NFD", name): {}
               for name in (REQUIRED_CORE, extra_name, doc_name)}
    searches = []

    def search(query, limit, *, exclude_paths):
        searches.append((query, limit, set(exclude_paths)))
        return [{"path": doc_name}]

    db = SimpleNamespace(state={"files": indexed, "commit": commit}, search=search)
    first = read(db, tmp_path, "context")
    ctx = first["required_context"]
    assert first["commit"] == commit
    assert ctx["status"] == "ready"
    assert len(ctx["documents"]) == 2
    assert unicodedata.normalize("NFC", ctx["documents"][0]["path"]) == REQUIRED_CORE
    assert ctx["documents"][0]["text"] == "# 기본 지침\n확정된 자료를 확인한다."
    assert ctx["unavailable"] == []

    found = read(db, tmp_path, "search", "운영", limit=2)
    assert found["required_context"] == ctx
    assert found["results"] == [{"path": doc_name, "rule_status": "관리 문서"}]
    assert searches == [("운영", 2, {unicodedata.normalize("NFD", REQUIRED_CORE),
                                     unicodedata.normalize("NFD", extra_name)})]
    assert read(db, tmp_path, "list")["required_context"] == ctx
    full = read(db, tmp_path, "get", doc_name)
    assert full["required_context"] == ctx
    assert full["text"] == "저장소에 기록된 내용"


def test_required_context_incomplete(monkeypatch, tmp_path):
    def text(self, path, max_bytes=4_000_000):
        if path == REQUIRED_CORE:
            return "x" * 8001
        return "다른 지침"

    monkeypatch.setattr(IndexedRevision, "text", text)
    db = SimpleNamespace(state={"files": {REQUIRED_CORE: {}, "필수지침/추가.md": {}},
                                "commit": "a" * 40})
    ctx = read(db, tmp_path, "context")["required_context"]
    assert ctx["status"] == "incomplete"
    assert ctx["unavailable"] == [
        {"path": REQUIRED_CORE, "reason": "required_context_too_long"}]
    assert ctx["documents"] == [{"path": "필수지침/추가.md", "text": "다른 지침"}]


def test_required_core_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(IndexedRevision, "text",
                        lambda self, path, max_bytes: "추가 지침")
    db = SimpleNamespace(state={"files": {"필수지침/추가.md": {}}, "commit": "a" * 40})
    ctx = read(db, tmp_path, "context")["required_context"]
    assert ctx["status"] == "incomplete"
    assert ctx["unavailable"] == [
        {"path": REQUIRED_CORE, "reason": "missing_core_document"}]


@pytest.mark.parametrize("action,value", [
    ("context", ""), ("search", "검색"), ("get", "문서.md"), ("rules", ("개발", [])),
])
def test_missing_revision_stops_work(tmp_path, action, value):
    db = SimpleNamespace(state={"files": {REQUIRED_CORE: {}, "문서.md": {}}, "commit": "a" * 40})
    result = read(db, tmp_path, action, value)
    assert result["blocked"] is True
    assert result["reason"] == "required_context_incomplete"
    assert "중단" in result["message"]
    assert result["required_context"]["unavailable"] == [
        {"path": REQUIRED_CORE, "reason": "git_read_failed"}]
    assert not {"results", "text", "rules", "categories"}.intersection(result)


def test_unavailable_index_stops_work(tmp_path):
    result = read(None, tmp_path, "context")
    assert result["blocked"] and result["reason"] == "index_unavailable"
    assert result["required_context"]["status"] == "missing"


def test_category_failure_preserves_guidance(monkeypatch, tmp_path):
    monkeypatch.setattr(IndexedRevision, "text", lambda self, path, max_bytes: "지침")
    db = SimpleNamespace(state={"files": {REQUIRED_CORE: {}}, "commit": "a" * 40})
    result = read(db, tmp_path, "context")
    assert result["blocked"] and result["reason"] == "category_tree_unavailable"
    assert result["required_context"]["status"] == "ready"
