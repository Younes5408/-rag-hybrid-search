# RAG Phase 2 — Hybrid Search (BM25 + RRF) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add sparse keyword retrieval (BM25) and Reciprocal Rank Fusion alongside the existing Phase 1 dense retrieval, expose hybrid retrieval through the API, and provide a comparison harness that makes the dense-vs-sparse-vs-hybrid difference visible.

**Architecture:** ChromaDB stays the single source of truth for chunks; the BM25 index is built in memory at startup from `store.all_chunks()`. A pure `reciprocal_rank_fusion` function merges the two ranked ID lists. A new `HybridRetriever` composes the existing dense `Retriever` + the `KeywordIndex` and fuses with RRF. The Phase 1 dense `Retriever` is changed only by adding a backward-compatible optional `k` argument to `retrieve()`.

**Tech Stack:** Python 3.11+ (running on 3.14), `rank-bm25` (pure Python), existing stack (sentence-transformers, ChromaDB 1.5.x, FastAPI, pytest).

---

## Conventions
- Repo root: `C:/Users/abd/Desktop/RAG hybrid Search`. Windows. Run pytest with `./.venv/Scripts/python.exe -m pytest ...`.
- Commit per task on the default branch `main` (user consented). End every commit message with:
  `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`
- Use the native Write/Edit tools for files. TDD: failing test first.
- No test may call the real Groq API (the existing gated live test is the only exception).

## Existing code this builds on (do NOT rewrite)
- `rag/models.py`: `Chunk(id, text, source, title, chunk_index)`, `RetrievedChunk(chunk, score)`, `Answer(text, sources)`.
- `rag/retriever.py`: `Retriever(embedder, store, top_k=4)` with `retrieve(query)` (dense-only).
- `rag/vector_store.py`: `VectorStore` Protocol, `InMemoryVectorStore`, `ChromaVectorStore` (both have `add`, `query`).
- `rag/embedder.py`, `rag/generator.py`, `rag/citations.py`, `rag/pipeline.py` (`QueryService`), `rag/api.py`, `rag/config.py`.
- `tests/conftest.py`: `fake_embedder`, `sample_chunks`, `fake_generator` fixtures.

## File Structure (this phase)
```
rag/
  keyword_index.py   # NEW: tokenize() + KeywordIndex (BM25)
  fusion.py          # NEW: reciprocal_rank_fusion()
  retriever.py       # MODIFY: optional k on retrieve(); add HybridRetriever
  vector_store.py    # MODIFY: add all_chunks() to Protocol + both impls
  compare.py         # NEW: compare_modes() + main() comparison harness
  api.py             # MODIFY: wire HybridRetriever into get_query_service
tests/
  test_keyword_index.py  # NEW
  test_fusion.py         # NEW
  test_retriever.py      # MODIFY: add HybridRetriever tests
  test_vector_store.py   # MODIFY: add all_chunks tests
  test_compare.py        # NEW
requirements.txt     # MODIFY: add rank-bm25
```

---

### Task 1: Add rank-bm25 dependency

**Files:** Modify `requirements.txt`

- [ ] **Step 1: Add the dependency line** to `requirements.txt` (append after `chromadb==1.5.*`):
```
rank-bm25==0.2.*
```

- [ ] **Step 2: Install it**

Run: `./.venv/Scripts/python.exe -m pip install "rank-bm25==0.2.*"`
Expected: installs successfully (pure Python, depends on numpy which is already present).

- [ ] **Step 3: Verify import**

Run: `./.venv/Scripts/python.exe -c "from rank_bm25 import BM25Okapi; print('ok')"`
Expected: prints `ok`.

- [ ] **Step 4: Commit**
```bash
git add requirements.txt
git commit -m "chore: add rank-bm25 dependency for sparse search"
```

---

### Task 2: KeywordIndex (BM25) + tokenizer

**Files:** Create `rag/keyword_index.py`, Test `tests/test_keyword_index.py`

- [ ] **Step 1: Write the failing test** in `tests/test_keyword_index.py`
```python
from rag.keyword_index import KeywordIndex, tokenize
from rag.models import Chunk


def _chunk(cid, text):
    return Chunk(id=cid, text=text, source=f"{cid}.md", title=cid, chunk_index=0)


def test_tokenize_lowercases_and_splits_on_nonalnum():
    assert tokenize("Hello, World! SEV1-alert") == ["hello", "world", "sev1", "alert"]


def test_search_ranks_exact_keyword_match_first():
    chunks = [
        _chunk("pto", "Employees accrue 20 days of paid time off per year."),
        _chunk("sec", "The password rotation policy requires at least 14 characters."),
        _chunk("exp", "Submit expense claims within 30 days with a receipt."),
    ]
    index = KeywordIndex(chunks)
    # BM25 matches exact tokens (no stemming): query words appear verbatim in "sec".
    results = index.search("password rotation policy", k=2)
    assert results[0].chunk.id == "sec"
    assert len(results) == 2
    assert results[0].score >= results[1].score


def test_empty_index_returns_empty():
    assert KeywordIndex([]).search("anything", k=3) == []


def test_search_returns_at_most_k():
    chunks = [_chunk(str(i), f"word{i} common") for i in range(5)]
    assert len(KeywordIndex(chunks).search("common", k=2)) == 2
```

- [ ] **Step 2: Run** `./.venv/Scripts/python.exe -m pytest tests/test_keyword_index.py -v` — verify FAIL (ModuleNotFoundError: No module named 'rag.keyword_index').

- [ ] **Step 3: Implement** `rag/keyword_index.py`
```python
import re
from rank_bm25 import BM25Okapi
from rag.models import Chunk, RetrievedChunk

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class KeywordIndex:
    """In-memory BM25 sparse index over a fixed list of chunks."""

    def __init__(self, chunks: list[Chunk]):
        self._chunks = list(chunks)
        if self._chunks:
            self._bm25 = BM25Okapi([tokenize(c.text) for c in self._chunks])
        else:
            self._bm25 = None

    def search(self, query: str, k: int) -> list[RetrievedChunk]:
        if not self._chunks:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(
            zip(self._chunks, scores), key=lambda cs: cs[1], reverse=True
        )
        return [RetrievedChunk(chunk=c, score=float(s)) for c, s in ranked[:k]]
```

- [ ] **Step 4: Run** `./.venv/Scripts/python.exe -m pytest tests/test_keyword_index.py -v` — verify 4 passed.

- [ ] **Step 5: Commit**
```bash
git add rag/keyword_index.py tests/test_keyword_index.py
git commit -m "feat: BM25 KeywordIndex with shared tokenizer"
```

---

### Task 3: Reciprocal Rank Fusion

**Files:** Create `rag/fusion.py`, Test `tests/test_fusion.py`

- [ ] **Step 1: Write the failing test** in `tests/test_fusion.py`
```python
from rag.fusion import reciprocal_rank_fusion


def test_fuses_two_lists_by_rank():
    dense = ["a", "b", "c"]
    sparse = ["b", "c", "d"]
    fused = reciprocal_rank_fusion([dense, sparse], k=60)
    ids = [doc_id for doc_id, _ in fused]
    # "b" is rank2 in dense and rank1 in sparse -> highest combined score
    assert ids[0] == "b"
    assert set(ids) == {"a", "b", "c", "d"}


def test_doc_in_both_lists_outranks_doc_in_one():
    fused = dict(reciprocal_rank_fusion([["x", "y"], ["x", "z"]], k=60))
    assert fused["x"] > fused["y"]
    assert fused["x"] > fused["z"]


def test_empty_input_returns_empty():
    assert reciprocal_rank_fusion([], k=60) == []
    assert reciprocal_rank_fusion([[], []], k=60) == []


def test_scores_sorted_descending():
    fused = reciprocal_rank_fusion([["a", "b", "c"]], k=60)
    scores = [s for _, s in fused]
    assert scores == sorted(scores, reverse=True)
```

- [ ] **Step 2: Run** `./.venv/Scripts/python.exe -m pytest tests/test_fusion.py -v` — verify FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement** `rag/fusion.py`
```python
def reciprocal_rank_fusion(
    ranked_lists: list[list[str]], k: int = 60
) -> list[tuple[str, float]]:
    """Combine several ranked lists of document ids into one ranking.

    RRF score for a doc = sum over lists of 1 / (k + rank), with rank starting
    at 1. Using rank position (not raw scores) avoids having to normalize
    incompatible score scales (e.g. cosine similarity vs BM25).
    """
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
```

- [ ] **Step 4: Run** `./.venv/Scripts/python.exe -m pytest tests/test_fusion.py -v` — verify 4 passed.

- [ ] **Step 5: Commit**
```bash
git add rag/fusion.py tests/test_fusion.py
git commit -m "feat: reciprocal rank fusion for combining ranked lists"
```

---

### Task 4: VectorStore.all_chunks()

**Files:** Modify `rag/vector_store.py`, Modify `tests/test_vector_store.py`

This lets the BM25 index be built from the same chunks stored in the vector store.

- [ ] **Step 1: Add the failing tests** to `tests/test_vector_store.py` (append; keep existing tests):
```python
def test_in_memory_all_chunks_returns_added_chunks(sample_chunks):
    store = InMemoryVectorStore()
    store.add(sample_chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}


def test_chroma_all_chunks_roundtrip(tmp_path, sample_chunks):
    from rag.vector_store import ChromaVectorStore
    store = ChromaVectorStore(persist_dir=str(tmp_path), collection="allchunks")
    store.add(sample_chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}
    hr = next(c for c in got if c.id == "hr::0")
    assert hr.source == "hr.md"
    assert hr.title == "PTO"
```
(Note: `InMemoryVectorStore` is already imported at the top of this test file from Task 7 of Phase 1.)

- [ ] **Step 2: Run** `./.venv/Scripts/python.exe -m pytest tests/test_vector_store.py -v` — verify the two new tests FAIL (AttributeError: 'InMemoryVectorStore' object has no attribute 'all_chunks').

- [ ] **Step 3: Modify** `rag/vector_store.py`:
  - Add to the `VectorStore` Protocol (after the `query` method signature):
```python
    def all_chunks(self) -> list[Chunk]:
        ...
```
  - Add to `InMemoryVectorStore`:
```python
    def all_chunks(self) -> list[Chunk]:
        return list(self._chunks)
```
  - Add to `ChromaVectorStore`:
```python
    def all_chunks(self) -> list[Chunk]:
        res = self._collection.get()
        out: list[Chunk] = []
        for cid, doc, meta in zip(res["ids"], res["documents"], res["metadatas"]):
            out.append(Chunk(id=cid, text=doc, source=meta["source"],
                             title=meta["title"], chunk_index=meta["chunk_index"]))
        return out
```

- [ ] **Step 4: Run** `./.venv/Scripts/python.exe -m pytest tests/test_vector_store.py -v` — verify all pass (5 total).

- [ ] **Step 5: Commit**
```bash
git add rag/vector_store.py tests/test_vector_store.py
git commit -m "feat: VectorStore.all_chunks() to source the BM25 index"
```

---

### Task 5: optional k on dense Retriever + HybridRetriever

**Files:** Modify `rag/retriever.py`, Modify `tests/test_retriever.py`

- [ ] **Step 1: Add the failing test** to `tests/test_retriever.py` (append; keep existing test and `StubEmbedder` if present — if the existing `StubEmbedder` differs, define a local one inside this test as shown):
```python
from rag.retriever import HybridRetriever
from rag.keyword_index import KeywordIndex


class _QueryStubEmbedder:
    """Embeds only the query string 'unique' -> vector matching chunk A."""
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


def test_hybrid_rescues_sparse_only_match():
    from rag.models import Chunk
    from rag.vector_store import InMemoryVectorStore

    a = Chunk(id="A", text="alpha alpha", source="A.md", title="A", chunk_index=0)
    b = Chunk(id="B", text="beta beta", source="B.md", title="B", chunk_index=0)
    c = Chunk(id="C", text="gamma unique", source="C.md", title="C", chunk_index=0)

    store = InMemoryVectorStore()
    # dense ranking for query vector [1,0]: A (1.0) > B (0.6) > C (0.0)
    store.add([a, b, c], [[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    keyword = KeywordIndex([a, b, c])

    # dense-only top-2 would be {A, B}; sparse puts C first (only doc with 'unique')
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=2,
                             candidate_k=3, rrf_k=60)
    ids = {rc.chunk.id for rc in hybrid.retrieve("unique")}
    assert ids == {"A", "C"}  # C rescued by sparse, A kept from dense


def test_dense_retriever_accepts_optional_k():
    from rag.models import Chunk
    from rag.vector_store import InMemoryVectorStore
    chunks = [Chunk(id=str(i), text="t", source="s", title="s", chunk_index=i)
              for i in range(5)]
    store = InMemoryVectorStore()
    store.add(chunks, [[1.0, 0.0] for _ in chunks])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    assert len(dense.retrieve("q")) == 2          # default top_k
    assert len(dense.retrieve("q", k=4)) == 4     # override
```

- [ ] **Step 2: Run** `./.venv/Scripts/python.exe -m pytest tests/test_retriever.py -v` — verify the new tests FAIL (ImportError: cannot import name 'HybridRetriever').

- [ ] **Step 3: Modify** `rag/retriever.py`:
  - Change `Retriever.retrieve` to accept an optional `k` (backward compatible):
```python
    def retrieve(self, query: str, k: int | None = None) -> list[RetrievedChunk]:
        query_vec = self._embedder.embed([query])[0]
        return self._store.query(query_vec, k=k if k is not None else self._top_k)
```
  - Append the `HybridRetriever` class (add the needed imports at the top: `from rag.keyword_index import KeywordIndex` and `from rag.fusion import reciprocal_rank_fusion`):
```python
class HybridRetriever:
    """Runs dense + sparse retrieval and fuses them with Reciprocal Rank Fusion."""

    def __init__(self, dense: Retriever, keyword: KeywordIndex, top_k: int = 4,
                 candidate_k: int = 20, rrf_k: int = 60):
        self._dense = dense
        self._keyword = keyword
        self._top_k = top_k
        self._candidate_k = candidate_k
        self._rrf_k = rrf_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        dense_hits = self._dense.retrieve(query, k=self._candidate_k)
        sparse_hits = self._keyword.search(query, k=self._candidate_k)

        by_id = {}
        for rc in [*dense_hits, *sparse_hits]:
            by_id.setdefault(rc.chunk.id, rc.chunk)

        dense_ids = [rc.chunk.id for rc in dense_hits]
        sparse_ids = [rc.chunk.id for rc in sparse_hits]
        fused = reciprocal_rank_fusion([dense_ids, sparse_ids], k=self._rrf_k)

        return [RetrievedChunk(chunk=by_id[doc_id], score=score)
                for doc_id, score in fused[:self._top_k]]
```

- [ ] **Step 4: Run** `./.venv/Scripts/python.exe -m pytest tests/test_retriever.py -v` — verify all pass (3 total: the original + 2 new).

- [ ] **Step 5: Commit**
```bash
git add rag/retriever.py tests/test_retriever.py
git commit -m "feat: HybridRetriever (dense + BM25 fused via RRF); optional k on dense retrieve"
```

---

### Task 6: Comparison harness

**Files:** Create `rag/compare.py`, Test `tests/test_compare.py`

Makes the dense-vs-sparse-vs-hybrid difference visible.

- [ ] **Step 1: Write the failing test** in `tests/test_compare.py`
```python
from rag.compare import compare_modes
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class _QueryStubEmbedder:
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


def _setup():
    a = Chunk(id="A", text="alpha alpha", source="A.md", title="A", chunk_index=0)
    b = Chunk(id="B", text="beta beta", source="B.md", title="B", chunk_index=0)
    c = Chunk(id="C", text="gamma unique", source="C.md", title="C", chunk_index=0)
    store = InMemoryVectorStore()
    store.add([a, b, c], [[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    keyword = KeywordIndex([a, b, c])
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=2,
                             candidate_k=3, rrf_k=60)
    return dense, keyword, hybrid


def test_compare_modes_returns_sources_per_mode():
    dense, keyword, hybrid = _setup()
    result = compare_modes("unique", dense, keyword, hybrid, k=2)
    assert set(result.keys()) == {"dense", "sparse", "hybrid"}
    assert result["dense"] == ["A.md", "B.md"]      # dense misses C
    assert result["sparse"][0] == "C.md"            # sparse finds C first
    assert "C.md" in result["hybrid"]               # hybrid rescues C
```

- [ ] **Step 2: Run** `./.venv/Scripts/python.exe -m pytest tests/test_compare.py -v` — verify FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement** `rag/compare.py`
```python
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex


def compare_modes(query: str, dense: Retriever, keyword: KeywordIndex,
                  hybrid: HybridRetriever, k: int = 4) -> dict[str, list[str]]:
    """Return the top-k source filenames each retrieval mode produces."""
    return {
        "dense": [rc.chunk.source for rc in dense.retrieve(query, k=k)],
        "sparse": [rc.chunk.source for rc in keyword.search(query, k=k)],
        "hybrid": [rc.chunk.source for rc in hybrid.retrieve(query)],
    }


def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.vector_store import ChromaVectorStore

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)

    questions = [
        "How many PTO days do employees get?",
        "What is the password rotation policy?",
        "What does SEV1 mean?",
        "How long is the probation period?",
        "What is the meal allowance when traveling internationally?",
    ]
    for q in questions:
        modes = compare_modes(q, dense, keyword, hybrid, k=settings.top_k)
        print(f"\nQ: {q}")
        for mode in ("dense", "sparse", "hybrid"):
            print(f"  {mode:6s}: {modes[mode]}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run** `./.venv/Scripts/python.exe -m pytest tests/test_compare.py -v` — verify 1 passed.

- [ ] **Step 5: Commit**
```bash
git add rag/compare.py tests/test_compare.py
git commit -m "feat: dense vs sparse vs hybrid comparison harness"
```

---

### Task 7: Wire hybrid into the API + README + full verification

**Files:** Modify `rag/api.py`, Modify `README.md`

- [ ] **Step 1: Modify** `get_query_service` in `rag/api.py` to build a HybridRetriever. Update the imports at the top to add:
```python
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
```
(replace the existing `from rag.retriever import Retriever` line). Then change the body of `get_query_service`:
```python
@lru_cache
def get_query_service() -> QueryService:
    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)
    generator = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    return QueryService(retriever=hybrid, generator=generator)
```
(`QueryService` calls `retriever.retrieve(question)`; `HybridRetriever` satisfies that — no change needed in `pipeline.py`.)

- [ ] **Step 2: Run the FULL suite** to confirm no regressions:

Run: `./.venv/Scripts/python.exe -m pytest -q`
Expected: all pass + 1 skipped (live). Report totals. (The existing `test_api.py` overrides `get_query_service`, so the wiring change is safe.)

- [ ] **Step 3: Real comparison harness run** (no Groq key needed — dense embeddings + BM25 only). First ensure the corpus is ingested:

Run: `./.venv/Scripts/python.exe -m rag.ingest`
Then run: `./.venv/Scripts/python.exe -m rag.compare`
Expected: prints, for each of the 5 questions, the top sources under `dense`, `sparse`, `hybrid`. Capture the output and include it in the report — it's the proof hybrid works. (Exact-term questions like "What does SEV1 mean?" should show sparse/hybrid surfacing `engineering_runbook.md`.)

- [ ] **Step 4: Update `README.md`** — add a "Hybrid search" subsection after the "Ingest the docs" section:
```markdown
## Compare retrieval modes (Phase 2)

Hybrid search combines dense vector search with BM25 keyword search, fused via
Reciprocal Rank Fusion. To see dense vs sparse vs hybrid side by side:

```bash
python -m rag.ingest      # if not already done
python -m rag.compare
```

The `/query` endpoint uses hybrid retrieval by default.
```

- [ ] **Step 5: Commit**
```bash
git add rag/api.py README.md
git commit -m "feat: serve hybrid retrieval from /query; document comparison harness"
```

---

## Definition of Done (Phase 2)
- `pytest` fully green (offline) with the new BM25, fusion, all_chunks, HybridRetriever, and compare tests.
- `python -m rag.compare` prints dense/sparse/hybrid sources for the sample questions, visibly showing where sparse rescues exact-term matches.
- `/query` serves hybrid retrieval; Phase 1 dense path remains intact (only an additive optional `k`).

## What's next
- **Phase 3:** evaluation harness (recall@k, MRR, citation correctness) — will reuse the comparison harness wiring.
