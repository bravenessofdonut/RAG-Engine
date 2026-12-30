"""Install desktop.txt before running bridge tests."""
import asyncio
from types import SimpleNamespace

import pytest
pytest.importorskip("fastmcp")
from mcp_bridge import Guard, read


def test_reject_unindexed_path(tmp_path):
    db = SimpleNamespace(state={"files": {"one.md": {}}, "commit": "a" * 40})
    assert read(db, tmp_path, "list")["paths"] == ["one.md"]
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
    guard = Guard(app, "127.0.0.1:8765", False)
    host = (b"host", b"127.0.0.1:8765")
    for headers in ([host], [host, (b"origin", b"https://example.org")], [(b"host", b"other")]):
        asyncio.run(guard({"type": "http", "headers": headers}, None, send))
    assert results == [200, 403, 403]


def test_local_app(tmp_path):
    from mcp_bridge import application
    assert application(None, None, tmp_path).remote is False
