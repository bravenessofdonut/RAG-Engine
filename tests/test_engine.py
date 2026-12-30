from pathlib import Path
import subprocess

import pytest
from tokenizers import Tokenizer, models, pre_tokenizers
from documents import chunks, sync
from engine import Engine, DIM


class Fake:
    version = "test"

    def __init__(self):
        self.tokenizer = Tokenizer(models.WordLevel({"?": 0}, unk_token="?"))
        self.tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
        self.calls = 0

    def encode(self, texts):
        self.calls += len(texts)
        return [[1.0, *([0.0] * (DIM - 1))] for _ in texts]


def test_sync(tmp_path):
    origin = tmp_path / "upstream"
    origin.mkdir()
    def git(*args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args], cwd=origin, check=True)
    git("init", "-b", "main")
    doc = origin / "sample.md"
    doc.write_text("one")
    git("add", ".")
    git("commit", "-m", "one")
    dest = tmp_path / "repo"
    url = origin.as_uri()
    initial = sync(dest, url)
    assert sync(dest, url) == initial
    doc.write_text("two")
    git("commit", "-am", "two")
    assert sync(dest, url) != initial
    assert (dest / "sample.md").read_text() == "two"
    (dest / "sample.md").write_text("local")
    with pytest.raises(ValueError):
        sync(dest, url)


def test_reuse_and_changes(tmp_path):
    folder = tmp_path / "docs"
    nested = folder / "한글"
    nested.mkdir(parents=True)
    file = nested / "policy.md"
    file.write_text("# 모듈\nHilt", encoding="utf8")
    (folder / "empty.md").touch()
    (folder / "ignore.txt").write_text("ignored")
    model = Fake()
    engine = Engine(tmp_path, model)
    try:
        assert engine.index(folder, "1") == (2, 0)
        ids = engine.active()
        assert len(ids) == 1
    finally:
        engine.close()
    engine = Engine(tmp_path, model)
    try:
        assert engine.active() == ids
        before = model.calls
        assert engine.index(folder, "1") == (0, 0)
        assert model.calls == before
        assert engine.search("Hilt")[0]["path"] == "한글/policy.md"
        file.write_text("changed")
        assert engine.index(folder, "2") == (1, 0)
        assert engine.search("changed")[0]["text"] == "changed"
        file.unlink()
        assert engine.index(folder, "3") == (0, 1)
        assert engine.search("changed") == []
    finally:
        engine.close()


def test_interrupted_update(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    doc = folder / "a.md"
    doc.write_text("previous")
    engine = Engine(tmp_path, Fake())
    try:
        engine.index(folder, "1")
        doc.write_text("new")
        (folder / "z.md").write_bytes(b"\xff")
        with pytest.raises(UnicodeDecodeError):
            engine.index(folder, "2")
        assert engine.search("new")[0]["text"] == "previous"
    finally:
        engine.close()


def test_sections():
    entries = list(chunks("a.md", "# A\n## B\n" + "word " * 800 + "last", Fake().tokenizer))
    assert entries[-1][0] == "A > B"
    assert entries[-1][1].endswith("last")
    assert len(entries) >= 3
    assert all(title == "A > B" for title, _, _ in entries)


def test_keyword_and_source(tmp_path):
    engine = Engine(tmp_path, Fake())
    try:
        engine.index(Path(__file__).parent / "fixtures", "demo")
        hit = engine.search("ProfileModule")[0]
        assert hit["path"].endswith("injection.md")
        assert "@Binds" in hit["text"]
        other_hits = engine.search("ProfileModule", exclude_paths=(hit["path"],))
        assert other_hits
        assert all(other["path"] != hit["path"] for other in other_hits)
    finally:
        engine.close()
