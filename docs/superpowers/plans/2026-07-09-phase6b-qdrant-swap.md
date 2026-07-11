# Phase 6b — Qdrant Swap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move retrieval from embedded-Chroma + in-process BM25 to **Qdrant** as a config-selectable backend — one collection with a named dense vector + a named sparse vector, **RRF fused server-side** — making the api pod stateless (`replicas>1` legal), behind the unchanged `SearchRetriever`/`VectorStore` seams.

**Architecture:** A new `rag/sparse.py` turns text into `{term_id: tf}` sparse vectors using the existing stemmed tokenizer (Option A: TF·IDF via Qdrant's `modifier=Idf`). `QdrantVectorStore` stores both vectors per point and exposes dense/sparse/hybrid queries; `QdrantHybridRetriever` issues one Query API call (two prefetches + `FusionQuery(RRF)`). A small `rag/factory.py` selects the backend from `Settings`, and the four composition roots (api/ingest/compare/evaluation) call it. Chroma + BM25 stay as the default local path; Qdrant is the compose + k8s backend.

**Tech Stack:** Python 3.14 (`./.venv/Scripts/python.exe`), `qdrant-client`, existing `sentence-transformers`/`snowballstemmer`, pytest, Qdrant `qdrant/qdrant` image, Docker Desktop k8s.

## Global Constraints

- **Repo root:** `C:/Users/abd/Desktop/RAG hybrid Search`; worktree `happy-ramanujan-bf39f1`, branch `claude/stoic-chebyshev-849a6f` (commit per task; **push only when the user asks**).
- **Commit identity:** author `Lyazidi Younes <197488127+Younes5408@users.noreply.github.com>` (already in git config); **NEVER add `Co-Authored-By` trailers**.
- **Python invocation (IMPORTANT):** the worktree has **no** `.venv`. Every step writes `./.venv/Scripts/python.exe` as shorthand — interpret it as the **main repo's** venv python at the absolute path `C:/Users/abd/Desktop/RAG hybrid Search/.venv/Scripts/python.exe`, **always invoked with the working directory set to the worktree root** (`C:/Users/abd/Desktop/RAG hybrid Search/.claude/worktrees/happy-ramanujan-bf39f1`). Because cwd is the worktree, `import rag` resolves to the worktree's source; the venv only supplies third-party packages (pytest, qdrant-client, …). `pip install` in Task 1 installs into that shared main-repo venv (additive; `main` simply won't import qdrant-client until merged).
- **Sparse strategy: Option A** — own stemmed tokenizer → `{crc32(term): tf}`; Qdrant `modifier=Idf`. Escalate to Option C (bake BM25 tf-saturation+length-norm into values) **only if** the eval re-run regresses below baseline (R@1 1.0, R@3 1.0, MRR 1.0).
- **Backend selection:** `RETRIEVAL_BACKEND` (`chroma` default | `qdrant`) + `QDRANT_URL` (default `http://localhost:6333`; the literal `:memory:` selects qdrant-client local mode for tests). Chroma path stays; in-memory BM25 retired **only on the qdrant path**.
- **Qdrant point IDs must be UUIDs** (Qdrant rejects arbitrary string ids like `"hr::0"`): point id = `uuid5(NAMESPACE_URL, chunk.id)`; the real chunk id + fields live in the payload. Same chunk id → same UUID → idempotent upsert.
- **No backend behavior change to the Chroma path**; existing 64 tests must stay green.
- **HTTP checks:** context-mode hook blocks curl in Bash — use PowerShell `Invoke-WebRequest`.

---

## Task 1: Dependency + compatibility spike (GATE)

Verifies `qdrant-client` installs and runs on Python 3.14 with named dense+sparse vectors and server-side RRF fusion in local mode. **If this fails, STOP and report** — the rest of the plan assumes the SDK. (Fallback path: Qdrant REST via `httpx`, which would require re-planning Tasks 3–4.)

**Files:**
- Modify: `requirements.txt`
- Create (temporary): `scratch_spike.py` (deleted at end of task; not committed)

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:
```
qdrant-client==1.*
```

- [ ] **Step 2: Install into the venv**

Run (from main repo root): `./.venv/Scripts/python.exe -m pip install "qdrant-client==1.*"`
Expected: installs without a build error. Record the resolved version (e.g. `1.12.x`).

- [ ] **Step 3: Write the spike script `scratch_spike.py`**

```python
from qdrant_client import QdrantClient, models

c = QdrantClient(location=":memory:")
c.create_collection(
    collection_name="spike",
    vectors_config={"dense": models.VectorParams(size=3, distance=models.Distance.COSINE)},
    sparse_vectors_config={"sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)},
)
c.upsert("spike", points=[
    models.PointStruct(id=1, payload={"tag": "a"},
        vector={"dense": [1.0, 0.0, 0.0], "sparse": models.SparseVector(indices=[10], values=[1.0])}),
    models.PointStruct(id=2, payload={"tag": "b"},
        vector={"dense": [0.0, 1.0, 0.0], "sparse": models.SparseVector(indices=[20], values=[1.0])}),
])
res = c.query_points(
    "spike",
    prefetch=[
        models.Prefetch(query=[1.0, 0.0, 0.0], using="dense", limit=5),
        models.Prefetch(query=models.SparseVector(indices=[20], values=[1.0]), using="sparse", limit=5),
    ],
    query=models.FusionQuery(fusion=models.Fusion.RRF),
    limit=2, with_payload=True,
)
print("FUSION_OK", [(p.payload["tag"], round(p.score, 4)) for p in res.points])
```

- [ ] **Step 4: Run the spike**

Run: `./.venv/Scripts/python.exe scratch_spike.py`
Expected: prints `FUSION_OK [('a', ...), ('b', ...)]` (both points returned, fused). If it errors on `query_points`/`FusionQuery`/`Modifier.IDF`, the local mode lacks Query-API fusion → note it; integration tests in later tasks must be gated behind a real Qdrant (`qdrant` marker) instead of `:memory:`. If `import qdrant_client` itself fails to build/import on 3.14 → **STOP, report, do not proceed**.

- [ ] **Step 5: Clean up + commit the dependency**

```bash
rm scratch_spike.py
git add requirements.txt
git commit -m "build: add qdrant-client dependency (Phase 6b spike verified on py3.14)"
```

---

## Task 2: `rag/sparse.py` — text → sparse vector (TDD)

**Files:**
- Create: `rag/sparse.py`
- Create: `tests/test_sparse.py`

**Interfaces:**
- Consumes: `rag.keyword_index.tokenize(text) -> list[str]` (existing stemmed tokenizer).
- Produces: `to_sparse(text: str) -> dict[int, float]` — keys are `zlib.crc32(term)` (uint32), values are term frequencies (float counts). Empty/whitespace text → `{}`.

- [ ] **Step 1: Write the failing test `tests/test_sparse.py`**

```python
import zlib
from rag.sparse import to_sparse


def test_empty_text_is_empty_sparse():
    assert to_sparse("") == {}
    assert to_sparse("   ") == {}


def test_term_frequencies_counted_by_hashed_id():
    sv = to_sparse("password password reset")
    pw = zlib.crc32(b"password")   # tokenizer stems 'password' -> 'password'
    assert sv[pw] == 2.0
    assert len(sv) == 2            # 'password' and 'reset'


def test_stemming_merges_morphological_variants():
    # tokenize() stems, so 'passwords' and 'password' share an id
    a = to_sparse("password")
    b = to_sparse("passwords")
    assert set(a.keys()) == set(b.keys())
```

- [ ] **Step 2: Run to verify it fails**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_sparse.py -v`
Expected: FAIL — `ModuleNotFoundError: rag.sparse`.

- [ ] **Step 3: Implement `rag/sparse.py`**

```python
import zlib
from collections import Counter
from rag.keyword_index import tokenize


def to_sparse(text: str) -> dict[int, float]:
    """Map text to a sparse vector {term_id: term_frequency} using the same
    stemmed tokenizer as the BM25 path. term_id is crc32(term) (a stable uint32);
    Qdrant applies the IDF weighting server-side (collection.modifier=Idf), so we
    only send term frequencies here."""
    counts = Counter(tokenize(text))
    return {zlib.crc32(term.encode("utf-8")): float(n) for term, n in counts.items()}
```

- [ ] **Step 4: Run to verify pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_sparse.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add rag/sparse.py tests/test_sparse.py
git commit -m "feat(retrieval): to_sparse — stemmed term-frequency sparse vectors for Qdrant IDF"
```

---

## Task 3: `QdrantVectorStore` (TDD, local-mode integration)

**Files:**
- Modify: `rag/vector_store.py` (append the class)
- Create: `tests/test_qdrant_store.py`

**Interfaces:**
- Consumes: `rag.models.Chunk`, `rag.models.RetrievedChunk`, `rag.sparse.to_sparse`, `qdrant_client`.
- Produces: `class QdrantVectorStore` with:
  - `__init__(self, url: str = "http://localhost:6333", collection: str = "docs", dim: int = 384)`
  - `add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None` (idempotent upsert; computes sparse internally)
  - `query(self, embedding: list[float], k: int) -> list[RetrievedChunk]` (dense-only; satisfies `VectorStore` Protocol)
  - `query_sparse(self, sparse: dict[int, float], k: int) -> list[RetrievedChunk]`
  - `query_hybrid(self, embedding: list[float], sparse: dict[int, float], k: int, candidate_k: int = 20) -> list[RetrievedChunk]`
  - `all_chunks(self) -> list[Chunk]`

> **Note on tests:** they use `url=":memory:"` (qdrant-client local mode) and share **one** store instance per test (local `:memory:` state is per-client). If Task 1 Step 4 found fusion unsupported in local mode, add `pytestmark = pytest.mark.qdrant` at the top of this file and register the marker in `pyproject`/`pytest.ini` (mirroring `live`), then run these against a real Qdrant.

- [ ] **Step 1: Write the failing test `tests/test_qdrant_store.py`**

```python
from rag.vector_store import QdrantVectorStore
from rag.sparse import to_sparse
from rag.models import Chunk


def _store():
    # local in-process Qdrant; dim=3 to match the tiny test vectors
    return QdrantVectorStore(url=":memory:", collection="t", dim=3)


CHUNKS = [
    Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
          source="hr.md", title="PTO", chunk_index=0),
    Chunk(id="exp::0", text="Submit expense claims within 30 days.",
          source="exp.md", title="Expenses", chunk_index=0),
    Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
          source="sec.md", title="Security", chunk_index=0),
]
DENSE = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def test_dense_query_roundtrip_and_payload():
    store = _store()
    store.add(CHUNKS, DENSE)
    hits = store.query([1.0, 0.0, 0.0], k=1)
    assert hits[0].chunk.id == "hr::0"
    assert hits[0].chunk.source == "hr.md"
    assert hits[0].chunk.title == "PTO"


def test_all_chunks_roundtrip():
    store = _store()
    store.add(CHUNKS, DENSE)
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}


def test_add_is_idempotent_by_id():
    store = _store()
    store.add(CHUNKS, DENSE)
    updated = Chunk(id="hr::0", text="PTO is now 25 days.",
                    source="hr.md", title="PTO", chunk_index=0)
    store.add([updated], [[1.0, 0.0, 0.0]])   # same id -> overwrite
    got = store.all_chunks()
    assert len(got) == 3
    assert next(c for c in got if c.id == "hr::0").text == "PTO is now 25 days."


def test_sparse_query_finds_keyword_match():
    store = _store()
    store.add(CHUNKS, DENSE)
    hits = store.query_sparse(to_sparse("passwords"), k=1)
    assert hits[0].chunk.id == "sec::0"


def test_hybrid_query_returns_ranked_chunks():
    store = _store()
    store.add(CHUNKS, DENSE)
    # dense points at hr, sparse points at security -> both should surface
    hits = store.query_hybrid([1.0, 0.0, 0.0], to_sparse("passwords"), k=2, candidate_k=3)
    ids = {h.chunk.id for h in hits}
    assert "sec::0" in ids and "hr::0" in ids
```

- [ ] **Step 2: Run to verify it fails**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_qdrant_store.py -v`
Expected: FAIL — `ImportError: cannot import name 'QdrantVectorStore'`.

- [ ] **Step 3: Implement `QdrantVectorStore` (append to `rag/vector_store.py`)**

```python
class QdrantVectorStore:
    """Qdrant-backed store: one collection with a named `dense` vector and a
    named `sparse` vector (modifier=Idf). Server-side RRF fusion via the Query API.
    Point ids are uuid5(chunk.id) because Qdrant requires int/UUID ids; the real
    chunk id and fields live in the payload."""

    _DENSE = "dense"
    _SPARSE = "sparse"

    def __init__(self, url: str = "http://localhost:6333",
                 collection: str = "docs", dim: int = 384):
        from qdrant_client import QdrantClient, models
        self._models = models
        # ":memory:" selects qdrant-client's in-process local mode (tests).
        self._client = (QdrantClient(location=":memory:") if url == ":memory:"
                        else QdrantClient(url=url))
        self._collection = collection
        if not self._client.collection_exists(collection):
            self._client.create_collection(
                collection_name=collection,
                vectors_config={self._DENSE: models.VectorParams(
                    size=dim, distance=models.Distance.COSINE)},
                sparse_vectors_config={self._SPARSE: models.SparseVectorParams(
                    modifier=models.Modifier.IDF)},
            )

    # ---- helpers ----
    def _point_id(self, chunk_id: str) -> str:
        import uuid
        return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))

    def _sparse(self, sparse: dict[int, float]):
        return self._models.SparseVector(
            indices=list(sparse.keys()), values=list(sparse.values()))

    def _to_retrieved(self, points) -> list["RetrievedChunk"]:
        out = []
        for p in points:
            pl = p.payload
            chunk = Chunk(id=pl["chunk_id"], text=pl["text"], source=pl["source"],
                          title=pl["title"], chunk_index=pl["chunk_index"])
            out.append(RetrievedChunk(chunk=chunk, score=float(p.score)))
        return out

    # ---- writes ----
    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        from rag.sparse import to_sparse
        points = []
        for chunk, dense in zip(chunks, embeddings):
            points.append(self._models.PointStruct(
                id=self._point_id(chunk.id),
                vector={self._DENSE: dense, self._SPARSE: self._sparse(to_sparse(chunk.text))},
                payload={"chunk_id": chunk.id, "text": chunk.text, "source": chunk.source,
                         "title": chunk.title, "chunk_index": chunk.chunk_index},
            ))
        self._client.upsert(self._collection, points=points)

    # ---- reads ----
    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        res = self._client.query_points(
            self._collection, query=embedding, using=self._DENSE,
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def query_sparse(self, sparse: dict[int, float], k: int) -> list[RetrievedChunk]:
        res = self._client.query_points(
            self._collection, query=self._sparse(sparse), using=self._SPARSE,
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def query_hybrid(self, embedding: list[float], sparse: dict[int, float],
                     k: int, candidate_k: int = 20) -> list[RetrievedChunk]:
        m = self._models
        res = self._client.query_points(
            self._collection,
            prefetch=[
                m.Prefetch(query=embedding, using=self._DENSE, limit=candidate_k),
                m.Prefetch(query=self._sparse(sparse), using=self._SPARSE, limit=candidate_k),
            ],
            query=m.FusionQuery(fusion=m.Fusion.RRF),
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def all_chunks(self) -> list[Chunk]:
        points, _ = self._client.scroll(
            self._collection, limit=10_000, with_payload=True, with_vectors=False)
        return [Chunk(id=p.payload["chunk_id"], text=p.payload["text"],
                      source=p.payload["source"], title=p.payload["title"],
                      chunk_index=p.payload["chunk_index"]) for p in points]
```

- [ ] **Step 4: Run to verify pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_qdrant_store.py -v`
Expected: 5 passed. (If fusion unsupported in local mode per Task 1, these run under the `qdrant` marker against a real Qdrant.)

- [ ] **Step 5: Commit**

```bash
git add rag/vector_store.py tests/test_qdrant_store.py
git commit -m "feat(retrieval): QdrantVectorStore — named dense+sparse vectors, server-side RRF, idempotent upsert"
```

---

## Task 4: `QdrantHybridRetriever` (TDD)

**Files:**
- Modify: `rag/retriever.py` (append the class)
- Modify: `tests/test_retriever.py` (append tests)

**Interfaces:**
- Consumes: an `Embedder` (`embed(list[str]) -> list[list[float]]`), a `QdrantVectorStore` (`query_hybrid`), `rag.sparse.to_sparse`.
- Produces: `class QdrantHybridRetriever(embedder, store, top_k=4, candidate_k=20)` implementing `SearchRetriever.retrieve(query) -> list[RetrievedChunk]`.

- [ ] **Step 1: Write the failing test (append to `tests/test_retriever.py`)**

```python
from rag.retriever import QdrantHybridRetriever
from rag.vector_store import QdrantVectorStore
from rag.models import Chunk as _Chunk


class _ThreeDimEmbedder:
    """query 'pto' -> hr vector; anything else -> zero-ish."""
    def embed(self, texts):
        return [[1.0, 0.0, 0.0] if "pto" in t.lower() else [0.0, 0.0, 0.1]
                for t in texts]


def test_qdrant_hybrid_retriever_is_search_retriever_and_retrieves():
    store = QdrantVectorStore(url=":memory:", collection="r", dim=3)
    chunks = [
        _Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
               source="hr.md", title="PTO", chunk_index=0),
        _Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
               source="sec.md", title="Security", chunk_index=0),
    ]
    store.add(chunks, [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    r = QdrantHybridRetriever(embedder=_ThreeDimEmbedder(), store=store,
                              top_k=2, candidate_k=2)
    assert isinstance(r, SearchRetriever)
    hits = r.retrieve("pto")               # dense favors hr
    assert hits[0].chunk.source == "hr.md"
```

- [ ] **Step 2: Run to verify it fails**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_retriever.py::test_qdrant_hybrid_retriever_is_search_retriever_and_retrieves -v`
Expected: FAIL — `ImportError: cannot import name 'QdrantHybridRetriever'`.

- [ ] **Step 3: Implement (append to `rag/retriever.py`)**

```python
class QdrantHybridRetriever:
    """Server-side hybrid: embeds the query (dense) + tokenizes it (sparse) and
    lets Qdrant fuse them with RRF. Holds no index -> the api pod is stateless."""

    def __init__(self, embedder, store, top_k: int = 4, candidate_k: int = 20):
        self._embedder = embedder
        self._store = store
        self._top_k = top_k
        self._candidate_k = candidate_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        from rag.sparse import to_sparse
        dense_vec = self._embedder.embed([query])[0]
        return self._store.query_hybrid(
            dense_vec, to_sparse(query), k=self._top_k, candidate_k=self._candidate_k)
```

- [ ] **Step 4: Run to verify pass (and the whole retriever file)**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_retriever.py -v`
Expected: all retriever tests pass (existing + new).

- [ ] **Step 5: Commit**

```bash
git add rag/retriever.py tests/test_retriever.py
git commit -m "feat(retrieval): QdrantHybridRetriever behind the SearchRetriever seam"
```

---

## Task 5: Config — backend selector (TDD)

**Files:**
- Modify: `rag/config.py`
- Modify: `tests/test_config.py` (append)

**Interfaces:**
- Produces: `Settings.retrieval_backend: str` (env `RETRIEVAL_BACKEND`, default `"chroma"`), `Settings.qdrant_url: str` (env `QDRANT_URL`, default `"http://localhost:6333"`).

- [ ] **Step 1: Write the failing test (append to `tests/test_config.py`)**

```python
def test_settings_backend_defaults(monkeypatch):
    monkeypatch.delenv("RETRIEVAL_BACKEND", raising=False)
    monkeypatch.delenv("QDRANT_URL", raising=False)
    s = Settings.from_env()
    assert s.retrieval_backend == "chroma"
    assert s.qdrant_url == "http://localhost:6333"


def test_settings_backend_from_env(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_BACKEND", "qdrant")
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    s = Settings.from_env()
    assert s.retrieval_backend == "qdrant"
    assert s.qdrant_url == "http://qdrant:6333"
```

- [ ] **Step 2: Run to verify it fails**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_config.py -v`
Expected: FAIL — `AttributeError: 'Settings' object has no attribute 'retrieval_backend'`.

- [ ] **Step 3: Implement (edit `rag/config.py`)**

Add two fields to the `Settings` dataclass (after `top_k: int`):
```python
    retrieval_backend: str
    qdrant_url: str
```
And in `from_env()`'s `return cls(...)`, add:
```python
            retrieval_backend=os.getenv("RETRIEVAL_BACKEND", "chroma"),
            qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
```

- [ ] **Step 4: Run to verify pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_config.py -v`
Expected: all config tests pass.

- [ ] **Step 5: Commit**

```bash
git add rag/config.py tests/test_config.py
git commit -m "feat(config): RETRIEVAL_BACKEND + QDRANT_URL settings"
```

---

## Task 6: Backend factory (TDD, DRY)

Centralizes backend selection so the four composition roots don't each duplicate the branch.

**Files:**
- Create: `rag/factory.py`
- Create: `tests/test_factory.py`

**Interfaces:**
- Consumes: `Settings`, `Embedder`, `rag.vector_store.{ChromaVectorStore,QdrantVectorStore}`, `rag.retriever.{Retriever,HybridRetriever,QdrantHybridRetriever}`, `rag.keyword_index.KeywordIndex`.
- Produces:
  - `make_store(settings: Settings) -> VectorStore` — `QdrantVectorStore(url=settings.qdrant_url)` when `retrieval_backend == "qdrant"`, else `ChromaVectorStore(persist_dir=settings.chroma_dir)`.
  - `make_hybrid_retriever(settings, embedder, store) -> SearchRetriever` — `QdrantHybridRetriever` on the qdrant path (no `KeywordIndex`), else the dense+`KeywordIndex`+`HybridRetriever` stack.

- [ ] **Step 1: Write the failing test `tests/test_factory.py`**

```python
from dataclasses import replace
from rag.config import Settings
from rag.factory import make_store, make_hybrid_retriever
from rag.vector_store import QdrantVectorStore, ChromaVectorStore
from rag.retriever import QdrantHybridRetriever, HybridRetriever


def _settings(**over):
    base = Settings(groq_api_key="", groq_model="m", embedding_model="all-MiniLM-L6-v2",
                    chroma_dir=".chroma", docs_dir="docs/company", chunk_size=600,
                    chunk_overlap=100, top_k=4, retrieval_backend="chroma",
                    qdrant_url=":memory:")
    return replace(base, **over)


class _FakeEmbedder:
    def embed(self, texts):
        return [[0.0] * 384 for _ in texts]


def test_make_store_selects_qdrant():
    store = make_store(_settings(retrieval_backend="qdrant"))
    assert isinstance(store, QdrantVectorStore)


def test_make_store_defaults_to_chroma(tmp_path):
    store = make_store(_settings(retrieval_backend="chroma", chroma_dir=str(tmp_path)))
    assert isinstance(store, ChromaVectorStore)


def test_make_hybrid_retriever_qdrant_path():
    s = _settings(retrieval_backend="qdrant")
    store = make_store(s)
    r = make_hybrid_retriever(s, _FakeEmbedder(), store)
    assert isinstance(r, QdrantHybridRetriever)


def test_make_hybrid_retriever_chroma_path(tmp_path):
    s = _settings(retrieval_backend="chroma", chroma_dir=str(tmp_path))
    store = make_store(s)
    r = make_hybrid_retriever(s, _FakeEmbedder(), store)
    assert isinstance(r, HybridRetriever)
```

- [ ] **Step 2: Run to verify it fails**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_factory.py -v`
Expected: FAIL — `ModuleNotFoundError: rag.factory`.

- [ ] **Step 3: Implement `rag/factory.py`**

```python
from rag.config import Settings
from rag.vector_store import VectorStore, ChromaVectorStore, QdrantVectorStore
from rag.retriever import (Retriever, HybridRetriever, QdrantHybridRetriever,
                           SearchRetriever)
from rag.keyword_index import KeywordIndex


def make_store(settings: Settings) -> VectorStore:
    if settings.retrieval_backend == "qdrant":
        return QdrantVectorStore(url=settings.qdrant_url)
    return ChromaVectorStore(persist_dir=settings.chroma_dir)


def make_hybrid_retriever(settings: Settings, embedder, store) -> SearchRetriever:
    if settings.retrieval_backend == "qdrant":
        # server-side sparse -> no in-memory BM25 index
        return QdrantHybridRetriever(embedder=embedder, store=store, top_k=settings.top_k)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    return HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)
```

- [ ] **Step 4: Run to verify pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_factory.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add rag/factory.py tests/test_factory.py
git commit -m "feat(retrieval): backend factory (make_store / make_hybrid_retriever)"
```

---

## Task 7: Wire composition roots to the factory

Point api/ingest/compare/evaluation at the factory. Chroma stays the default so existing tests pass unchanged.

**Files:**
- Modify: `rag/api.py`, `rag/ingest.py`, `rag/compare.py`, `rag/evaluation.py`
- Modify: `tests/test_ingest.py` (add a qdrant-path test)

**Interfaces:**
- Consumes: `rag.factory.make_store`, `rag.factory.make_hybrid_retriever`.

- [ ] **Step 1: Write the failing test (append to `tests/test_ingest.py`)**

```python
def test_ingest_documents_writes_to_qdrant_store(tmp_path, sample_chunks):
    """ingest_documents() is store-agnostic: it must drive a QdrantVectorStore
    through the same VectorStore.add contract as Chroma."""
    import hashlib
    from rag.vector_store import QdrantVectorStore
    from rag.ingest import ingest_documents
    from rag.chunker import Chunker

    # write the sample chunks' text as docs so ingest_documents has a corpus
    for c in sample_chunks:
        (tmp_path / c.source).write_text(c.text, encoding="utf-8")

    class _Emb:
        def embed(self, texts):
            return [[b / 255.0 for b in hashlib.sha256(t.encode()).digest()[:8]]
                    for t in texts]

    store = QdrantVectorStore(url=":memory:", collection="ing", dim=8)
    n = ingest_documents(str(tmp_path), Chunker(600, 100), _Emb(), store)
    assert n >= 3
    assert {c.source for c in store.all_chunks()} == {"hr.md", "exp.md", "sec.md"}
```
> Verify `load_documents` reads `.md` files from a directory (it does — see `rag/loader.py`); adjust the written filenames/extension if the loader expects a different layout.

- [ ] **Step 2: Run to verify it fails (or is red for the right reason)**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_ingest.py -v`
Expected: the new test fails only if `QdrantVectorStore` import path is wrong; otherwise it should pass once Task 3 is in. (This test mainly guards the ingest→Qdrant contract.)

- [ ] **Step 3: Edit `rag/api.py`** — replace the body of `get_query_service()`:

```python
@lru_cache
def get_query_service() -> QueryService:
    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = make_store(settings)
    retriever = make_hybrid_retriever(settings, embedder, store)
    generator = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    return QueryService(retriever=retriever, generator=generator)
```
And fix imports at the top of `rag/api.py`: remove the now-unused `Retriever, HybridRetriever`, `KeywordIndex`, `ChromaVectorStore` imports and add:
```python
from rag.factory import make_store, make_hybrid_retriever
```
(Keep `SentenceTransformerEmbedder`, `GroqGenerator`, `QueryService`, `Settings`.)

- [ ] **Step 4: Edit `rag/ingest.py` `main()`** — replace the Chroma-specific store construction:

```python
def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.factory import make_store

    settings = Settings.from_env()
    chunker = Chunker(settings.chunk_size, settings.chunk_overlap)
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = make_store(settings)
    count = ingest_documents(settings.docs_dir, chunker, embedder, store)
    dest = settings.qdrant_url if settings.retrieval_backend == "qdrant" else settings.chroma_dir
    print(f"Ingested {count} chunks from {settings.docs_dir} into {dest}")
```

- [ ] **Step 5: Edit `rag/compare.py` `main()`** — build via factory and branch the sparse/hybrid columns:

```python
def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.factory import make_store, make_hybrid_retriever
    from rag.retriever import Retriever

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = make_store(settings)
    hybrid = make_hybrid_retriever(settings, embedder, store)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)

    questions = [
        "How many PTO days do employees get?",
        "What is the password rotation policy?",
        "What does SEV1 mean?",
        "How long is the probation period?",
        "What is the meal allowance when traveling internationally?",
    ]
    for q in questions:
        print(f"\nQ: {q}")
        print(f"  dense : {[rc.chunk.source for rc in dense.retrieve(q, k=settings.top_k)]}")
        print(f"  hybrid: {[rc.chunk.source for rc in hybrid.retrieve(q)]}")
```
> The `compare_modes` helper and its test are unchanged; only `main()` is rewired. (Sparse-only column is dropped from the CLI to avoid a backend-specific branch; hybrid is the meaningful comparison.)

- [ ] **Step 6: Edit `rag/evaluation.py` `_build_retrievers()`** — make it backend-aware:

```python
def _build_retrievers(top_k: int):
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.factory import make_store, make_hybrid_retriever
    from rag.retriever import Retriever

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = make_store(settings)
    dense = Retriever(embedder=embedder, store=store, top_k=top_k)
    hybrid = make_hybrid_retriever(settings, embedder, store)
    return dense, hybrid


def main() -> None:
    import os
    ks = [1, 3, 5]
    max_k = max(ks)
    dataset = load_dataset("eval/questions.json")
    dense, hybrid = _build_retrievers(top_k=max_k)

    modes = {
        "dense": lambda q: dense.retrieve(q, k=max_k),
        "hybrid": lambda q: hybrid.retrieve(q),
    }
    in_corpus = sum(1 for d in dataset if not d.get("expect_refusal"))
    print(f"Retrieval scorecard (n={in_corpus} in-corpus questions)")
    header = f"  {'mode':6s}  " + "  ".join(f"R@{k}" for k in ks) + "  span@3    MRR"
    print(header)
    for name, fn in modes.items():
        r = evaluate_retrieval(dataset, fn, ks)
        recalls = "  ".join(f"{r['recall'][k]:.3f}" for k in ks)
        print(f"  {name:6s}  {recalls}  {r['span_recall'][3]:>6.3f}  {r['mrr']:.3f}")

    if os.getenv("RUN_GROQ_LIVE") == "1":
        from rag.config import Settings
        from rag.generator import GroqGenerator
        from rag.pipeline import QueryService
        settings = Settings.from_env()
        service = QueryService(
            retriever=hybrid,
            generator=GroqGenerator(api_key=settings.groq_api_key,
                                    model=settings.groq_model))
        a = evaluate_answers(dataset, lambda q: service.answer(q))
        print(f"\nAnswer eval (hybrid + live Groq): "
              f"accuracy {a['accuracy']:.3f} over {a['n']} questions")
    else:
        print("\n(Set RUN_GROQ_LIVE=1 to also run answer-quality eval against Groq.)")
```
> The standalone `sparse` scorecard row is dropped (it was BM25-specific). Dense + hybrid remain, which is what the parity check compares. If `tests/test_evaluation.py` asserts `_build_retrievers` returns a 3-tuple, update that test to the 2-tuple `(dense, hybrid)`.

- [ ] **Step 7: Run the full suite (chroma default path)**

Run (from main repo root): `./.venv/Scripts/python.exe -m pytest -q`
Expected: all previously-green tests still pass (64) + new sparse/qdrant/factory/config tests; live tests skipped. If `test_compare.py`/`test_evaluation.py` referenced the removed `sparse`/tuple shape, fix those assertions as noted.

- [ ] **Step 8: Commit**

```bash
git add rag/api.py rag/ingest.py rag/compare.py rag/evaluation.py tests/
git commit -m "refactor(retrieval): composition roots select backend via factory (chroma default)"
```

---

## Task 8: Eval parity re-run against a real Qdrant (verification)

Proves the Qdrant hybrid path matches the baseline before touching deploy manifests.

**Files:** none (runtime verification; records a result in the commit message / notes).

- [ ] **Step 1: Start a local Qdrant**

```bash
docker run -d --name qdrant-eval -p 6333:6333 qdrant/qdrant:latest
```
Wait until ready (PowerShell): `Invoke-WebRequest http://localhost:6333/readyz` → 200.

- [ ] **Step 2: Ingest the real corpus into Qdrant**

Run (main repo root, env inline):
```bash
RETRIEVAL_BACKEND=qdrant QDRANT_URL=http://localhost:6333 ./.venv/Scripts/python.exe -m rag.ingest
```
Expected: `Ingested 34 chunks ... into http://localhost:6333`.

- [ ] **Step 3: Run the scorecard on both backends and compare**

```bash
# baseline (chroma)
./.venv/Scripts/python.exe -m rag.evaluation
# qdrant
RETRIEVAL_BACKEND=qdrant QDRANT_URL=http://localhost:6333 ./.venv/Scripts/python.exe -m rag.evaluation
```
Expected: qdrant `hybrid` R@1 / R@3 / MRR **meet or beat** the chroma baseline (R@1 1.0, R@3 1.0, MRR 1.0). **If hybrid regresses:** STOP deploy work; escalate sparse to **Option C** (bake BM25 tf-saturation + length-norm into `to_sparse` values using ingest-time avgdl) as a new task, re-run, then continue.

- [ ] **Step 4: Tear down the eval container**

```bash
docker rm -f qdrant-eval
```

- [ ] **Step 5: Record the result**

Note the two scorecards in the Task 10 docs update (and the session log). No code commit unless Option C was needed.

---

## Task 9: docker-compose — add Qdrant service

**Files:**
- Modify: `compose.yaml`

- [ ] **Step 1: Edit `compose.yaml`** — add the `qdrant` service, switch `ingest`/`api` to the qdrant backend, and add the volume.

Add under `services:` (before `web`):
```yaml
  qdrant:
    image: qdrant/qdrant:latest
    volumes:
      - qdrant_data:/qdrant/storage
    healthcheck:
      test: ["CMD", "sh", "-c", "wget -qO- http://localhost:6333/readyz || exit 1"]
      interval: 5s
      timeout: 3s
      retries: 20
    restart: unless-stopped
```
In `ingest`: replace the `chroma_data` volume + `depends_on`/env so it targets Qdrant:
```yaml
    depends_on:
      qdrant:
        condition: service_healthy
    environment:
      HF_HUB_OFFLINE: "1"
      RETRIEVAL_BACKEND: "qdrant"
      QDRANT_URL: "http://qdrant:6333"
    volumes: []            # no chroma volume needed on the qdrant path
```
In `api`: add `qdrant` to `depends_on`, set backend env, drop the chroma volume:
```yaml
    depends_on:
      ingest:
        condition: service_completed_successfully
      qdrant:
        condition: service_healthy
    environment:
      HF_HUB_OFFLINE: "1"
      RETRIEVAL_BACKEND: "qdrant"
      QDRANT_URL: "http://qdrant:6333"
    volumes: []
```
Update the `volumes:` block at the bottom:
```yaml
volumes:
  qdrant_data:
```
(Remove `chroma_data` — no longer used by compose.)

- [ ] **Step 2: Verify compose end-to-end**

```bash
docker compose up --build -d
```
Wait, then (PowerShell): `Invoke-WebRequest http://localhost:8080/api/health` → 200; POST a question to `http://localhost:8080/api/query` → cited answer (real GROQ key in `.env`). Then `docker compose down`.

- [ ] **Step 3: Commit**

```bash
git add compose.yaml
git commit -m "feat(compose): Qdrant service; ingest/api use the qdrant backend"
```

---

## Task 10: Kubernetes — Qdrant StatefulSet + stateless multi-replica api

**Files:**
- Create: `k8s/07-qdrant.yaml`
- Modify: `k8s/01-config.yaml`, `k8s/03-ingest-job.yaml`, `k8s/04-api.yaml`

- [ ] **Step 1: Create `k8s/07-qdrant.yaml`**

```yaml
apiVersion: v1
kind: Service
metadata:
  name: qdrant
  namespace: rag
spec:
  clusterIP: None          # headless, for the StatefulSet
  selector:
    app: qdrant
  ports:
    - name: http
      port: 6333
      targetPort: 6333
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: qdrant
  namespace: rag
spec:
  serviceName: qdrant
  replicas: 1
  selector:
    matchLabels:
      app: qdrant
  template:
    metadata:
      labels:
        app: qdrant
    spec:
      securityContext:
        fsGroup: 1000
      containers:
        - name: qdrant
          image: qdrant/qdrant:latest
          ports:
            - containerPort: 6333
          volumeMounts:
            - name: qdrant-storage
              mountPath: /qdrant/storage
          readinessProbe:
            httpGet: { path: /readyz, port: 6333 }
            initialDelaySeconds: 5
            periodSeconds: 5
          livenessProbe:
            httpGet: { path: /livez, port: 6333 }
            initialDelaySeconds: 20
            periodSeconds: 15
  volumeClaimTemplates:
    - metadata:
        name: qdrant-storage
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 1Gi
```

- [ ] **Step 2: Edit `k8s/01-config.yaml`** — add backend env (keep the rest):

```yaml
  RETRIEVAL_BACKEND: "qdrant"
  QDRANT_URL: "http://qdrant:6333"
```

- [ ] **Step 3: Edit `k8s/03-ingest-job.yaml`** — drop the chroma-data mount, keep the model-cache PVC, add an initContainer that waits for Qdrant to be reachable.

Replace the Job's pod spec so it: mounts only `model-cache` at `/models` (`HF_HOME=/models`), pulls env from `rag-config`+`rag-secrets`, and gates on Qdrant:
```yaml
      initContainers:
        - name: wait-for-qdrant
          image: busybox:1.36
          command: ["sh", "-c", "until wget -qO- http://qdrant:6333/readyz; do echo waiting for qdrant...; sleep 3; done"]
      containers:
        - name: ingest
          image: rag-backend:latest
          imagePullPolicy: IfNotPresent
          command: ["python", "-m", "rag.ingest"]
          envFrom:
            - configMapRef: { name: rag-config }
            - secretRef: { name: rag-secrets }
          env:
            - name: HF_HOME
              value: /models
          volumeMounts:
            - name: model-cache
              mountPath: /models
      volumes:
        - name: model-cache
          persistentVolumeClaim:
            claimName: model-cache
```
(Keep the existing `metadata`, `backoffLimit`, `restartPolicy: Never`, `fsGroup: 1000`.)

- [ ] **Step 4: Edit `k8s/04-api.yaml`** — `replicas: 2`, drop the chroma volume + index initContainer, gate readiness on Qdrant having the collection populated.

- Set `replicas: 2` (update the comment: stateless api on Qdrant → multi-replica is legal; closes gaps #1/#2).
- Replace the `wait-for-index` initContainer with:
```yaml
      initContainers:
        - name: wait-for-qdrant-collection
          image: busybox:1.36
          command: ["sh", "-c", "until wget -qO- http://qdrant:6333/collections/docs | grep -q '\"status\":\"green\"'; do echo waiting for qdrant docs collection...; sleep 3; done"]
```
- Remove the `chroma-data` `volumeMounts` entry and the `chroma-data` `volumes` entry. Keep `envFrom` (now includes `RETRIEVAL_BACKEND`/`QDRANT_URL` from the ConfigMap), `HF_HUB_OFFLINE=1`, probes, resources, `fsGroup: 1000`, and the Service named `api`.

- [ ] **Step 5: Apply and verify**

```bash
kubectl apply -f k8s/07-qdrant.yaml
kubectl apply -f k8s/01-config.yaml
kubectl delete job rag-ingest -n rag --ignore-not-found
kubectl apply -f k8s/03-ingest-job.yaml
kubectl apply -f k8s/04-api.yaml
kubectl rollout status statefulset/qdrant -n rag --timeout=120s
kubectl wait -n rag --for=condition=complete job/rag-ingest --timeout=300s
kubectl rollout status deployment/rag-api -n rag --timeout=180s
kubectl get pods -n rag
```
Expected: `qdrant-0` Running, `rag-ingest` Completed, **`rag-api` 2/2 Ready**, web Running.
Then (PowerShell): `Invoke-WebRequest http://localhost/api/health` → 200; POST `http://localhost/api/query` → cited answer. Browser `http://localhost/` works.

- [ ] **Step 6: Commit**

```bash
git add k8s/07-qdrant.yaml k8s/01-config.yaml k8s/03-ingest-job.yaml k8s/04-api.yaml
git commit -m "feat(k8s): Qdrant StatefulSet+PVC; stateless api replicas:2; ingest targets Qdrant"
```

---

## Task 11: Docs + close-out

**Files:**
- Modify: `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md`
- Modify: memory `rag-project-state.md` (+ MEMORY.md unchanged)

- [ ] **Step 1: `README.md`** — under the k8s section, note that retrieval now runs on **Qdrant** (StatefulSet + PVC), the api runs `replicas: 2` (stateless), and how to select the backend locally (`RETRIEVAL_BACKEND=qdrant QDRANT_URL=...`). Mention `docker compose up` now starts a `qdrant` service.

- [ ] **Step 2: `docs/PRODUCTION.md`** — flip gaps **#1** (single-writer Chroma) and **#2** (in-memory BM25) to 🟢, noting they're closed by the Qdrant swap; update the api-replicas note (now `2`).

- [ ] **Step 3: `docs/learning/rag-tutor-brief.md`** — add a `✅ Phase 6b DONE: Qdrant swap` status line (named vectors, sparse vectors + IDF modifier, server-side RRF, StatefulSet+PVC, stateless multi-replica; record the eval-parity numbers from Task 8).

- [ ] **Step 4: Commit docs**

```bash
git add README.md docs/PRODUCTION.md docs/learning/rag-tutor-brief.md
git commit -m "docs: Phase 6b Qdrant swap complete — gaps #1/#2 closed, replicas:2, eval parity"
```

- [ ] **Step 5: Update memory** (outside the repo; not a git commit) — mark Phase 6b done in `rag-project-state.md`, set next = **6c (Prometheus+Grafana)**, and record the qdrant-client version + whether local-mode fusion worked or tests are `qdrant`-marker gated.

- [ ] **Step 6: Full green gate + finish**

Run: `./.venv/Scripts/python.exe -m pytest -q` → all pass (live/qdrant-marker skipped as configured).
Then use **superpowers:finishing-a-development-branch** to merge/PR per the user's choice.

---

## Self-Review (author checklist — completed)

**Spec coverage:** sparse Option A (T2) ✓; `QdrantVectorStore` dense+sparse+hybrid+idempotent (T3) ✓; `QdrantHybridRetriever` behind seam (T4) ✓; config selector (T5) ✓; factory DRYs 4 roots (T6/T7) ✓; eval parity gate + Option-C escalation (T8) ✓; compose Qdrant (T9) ✓; k8s StatefulSet+PVC + api replicas:2 + Qdrant readiness gate (T10) ✓; docs/gaps/memory (T11) ✓; compatibility spike gate first (T1) ✓; Chroma path retained + 64 tests green (T5/T7) ✓; UUID point-id + payload chunk_id handled (T3, Global Constraints) ✓.

**Placeholder scan:** none — every code/step is concrete.

**Type consistency:** `to_sparse -> dict[int,float]` used identically in T2/T3/T4; `QdrantVectorStore.{add,query,query_sparse,query_hybrid,all_chunks}` signatures match across T3/T4/T6; `make_store`/`make_hybrid_retriever` signatures match T6 defs and T7 calls; `Settings.retrieval_backend`/`qdrant_url` defined T5, used T6/T7; `_build_retrievers` returns 2-tuple consistently after T7 (test updated). Point id = `uuid5(NAMESPACE_URL, chunk.id)` everywhere; payload key `chunk_id` read back in `_to_retrieved`/`all_chunks`. ✓
