"""One writer per storage directory. Publish new IDs only after successful indexing."""
import hashlib
import json
import re
from uuid import uuid4

from qdrant_client import QdrantClient, models

from documents import chunks, documents
from encoder import DIM

TABLE = "knowledge"
FORMAT = "md-e5-v2"


class Engine:
    def __init__(self, home, encoder):
        self.encoder = encoder
        self.version = FORMAT + ":" + encoder.version
        self.manifest = home / "index.json"
        self.db = QdrantClient(path=str(home / "vectors"))
        try:
            if not self.db.collection_exists(TABLE):
                self.db.create_collection(TABLE, vectors_config=models.VectorParams(
                    size=DIM, distance=models.Distance.COSINE))
            self.state = (json.loads(self.manifest.read_text(encoding="utf-8"))
                          if self.manifest.exists() else {})
            self.records = {}
            cursor = None
            while True:
                rows, cursor = self.db.scroll(TABLE, limit=256, offset=cursor,
                                              with_payload=True, with_vectors=False)
                self.records.update({str(r.id): r.payload for r in rows})
                if cursor is None:
                    break
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def active(self):
        if self.state.get("version") != self.version:
            raise ValueError("사용 가능한 인덱스가 없습니다. 온라인 동기화가 필요합니다.")
        ids = [uid for doc in self.state["files"].values() for uid in doc["ids"]]
        if any(uid not in self.records for uid in ids):
            raise ValueError("일부 벡터가 없습니다. 동기화로 복구해 주세요.")
        return ids

    def index(self, folder, commit):
        old = self.state.get("files", {})
        files, changed = {}, 0
        for path, text in documents(folder):
            digest = hashlib.sha256(text.encode()).hexdigest()
            prior = old.get(path)
            if (self.state.get("version") == self.version and prior and prior["hash"] == digest
                    and all(uid in self.records for uid in prior["ids"])):
                files[path] = prior
                continue
            changed += 1
            ids = []
            parts = list(chunks(path, text, self.encoder.tokenizer))
            for start in range(0, len(parts), 8):
                batch = parts[start:start+8]
                vectors = self.encoder.encode([p[2] for p in batch])
                points = []
                for (title, excerpt, _), vector in zip(batch, vectors, strict=True):
                    uid = str(uuid4())
                    payload = dict(path=path, title=title, text=excerpt, part=len(ids))
                    points.append(models.PointStruct(id=uid, vector=vector, payload=payload))
                    self.records[uid] = payload
                    ids.append(uid)
                self.db.upsert(TABLE, points=points, wait=True)
            files[path] = dict(hash=digest, ids=ids)

        state = dict(version=self.version, commit=commit, files=files)
        if state != self.state:
            tmp = self.manifest.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.manifest)
            self.state = state
        stale = set(self.records).difference(self.active())
        if stale:
            self.db.delete(TABLE, points_selector=models.PointIdsList(points=list(stale)), wait=True)
            for uid in stale:
                del self.records[uid]
        return changed, len(old.keys() - files.keys())

    def search(self, query, limit=5, *, exclude_paths=()):
        excluded = set(exclude_paths)
        ids = [uid for uid in self.active() if self.records[uid]["path"] not in excluded]
        if not ids or not query.strip():
            return []
        vector = self.encoder.encode(["query: " + query.strip()])[0]
        hits = self.db.query_points(
            TABLE, query=vector, limit=min(len(ids), max(20, limit * 4)),
            query_filter=models.Filter(must=[models.HasIdCondition(has_id=ids)]),
            with_payload=False).points
        semantic = {str(h.id): h.score for h in hits}
        terms = set(re.findall(r"[\w]+", query.casefold()))
        matches = {}
        for uid in ids:
            doc = self.records[uid]
            content = " ".join(doc[k] for k in ("path", "title", "text")).casefold()
            count = sum(t in content for t in terms)
            if count:
                matches[uid] = count
        # Reciprocal rank fusion. Repeated mentions do not increase keyword weight.
        scores = {}
        for ranking, weight in [(semantic, 1.0), (matches, 0.6)]:
            previous = None
            for pos, uid in enumerate(sorted(ranking, key=ranking.get, reverse=True), 1):
                if ranking[uid] != previous:
                    rank = pos
                    previous = ranking[uid]
                scores[uid] = scores.get(uid, 0) + weight / (10 + rank)
        results, seen = [], set()
        for uid in sorted(scores, key=scores.get, reverse=True):
            doc = self.records[uid]
            if doc["path"] in seen:
                continue
            seen.add(doc["path"])
            results.append(dict(**doc, cosine=semantic.get(uid), score=scores[uid]))
            if len(results) == limit:
                break
        return results
