# RAG Vertical Slice (Phase 0 + Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working end-to-end RAG vertical slice — ingest synthetic company docs, embed them locally, store in ChromaDB, retrieve the most relevant chunks (dense-only), and generate a grounded answer with inline citations via Groq — all exercised through a FastAPI `/query` endpoint.

**Architecture:** Small single-responsibility modules behind interfaces. `Loader → Chunker → Embedder → VectorStore` is the offline ingestion path; `Retriever → Generator → Citations` is the online query path, orchestrated by a `QueryService`. The `Embedder`, `VectorStore`, and `Generator` interfaces (Python `Protocol`) have a real implementation and a fake/in-memory implementation so the whole pipeline is testable offline with zero API calls. Hybrid search (BM25), evaluation, UI, Docker, and Kubernetes are later phases.

**Tech Stack:** Python 3.11+, `sentence-transformers` (`all-MiniLM-L6-v2`, local/free), ChromaDB (file-based), Groq free-tier LLM (OpenAI-style), FastAPI + uvicorn, pytest + httpx, python-dotenv.

---

## Conventions

- All shell commands assume the project root `C:/Users/abd/Desktop/RAG hybrid Search` (referred to as the repo root). Activate the venv first (Task 1).
- On Windows PowerShell the venv activate command is `.\.venv\Scripts\Activate.ps1`; on bash it's `source .venv/Scripts/activate`.
- **Commit policy:** This plan includes commit steps (TDD frequent-commit discipline). They run against a local git repo initialized in Task 1. Nothing is pushed. Skip the commit steps if you prefer not to commit.
- **Groq quota rule:** No test in `tests/` (except the explicitly gated `tests/integration/test_groq_live.py`) may call Groq. Default `pytest` runs are fully offline.

## File Structure

```
rag/
  __init__.py
  config.py          # Settings loaded from environment/.env
  models.py          # Chunk, RetrievedChunk, Answer dataclasses
  loader.py          # Loader: read docs from disk -> (text, metadata)
  chunker.py         # Chunker: text -> list[Chunk] with stable IDs
  embedder.py        # Embedder Protocol + SentenceTransformerEmbedder
  vector_store.py    # VectorStore Protocol + ChromaVectorStore + InMemoryVectorStore
  retriever.py       # Retriever: dense search -> list[RetrievedChunk]
  generator.py       # Generator Protocol + prompt builder + GroqGenerator
  citations.py       # parse cited sources from an answer
  pipeline.py        # QueryService: retrieve -> generate -> attach citations
  ingest.py          # ingestion entrypoint (CLI)
  api.py             # FastAPI app: /health, /ingest, /query
tests/
  conftest.py        # FakeEmbedder, InMemoryVectorStore fixtures, sample chunks
  test_config.py
  test_chunker.py
  test_loader.py
  test_embedder.py
  test_vector_store.py
  test_retriever.py
  test_generator.py
  test_citations.py
  test_pipeline.py
  test_api.py
  integration/
    test_groq_live.py   # GATED: only runs with RUN_GROQ_LIVE=1
docs/company/        # synthetic corpus (Task 2)
requirements.txt
pytest.ini
.env.example
.gitignore
README.md
```

---

# Phase 0 — Foundation

### Task 1: Project skeleton, dependencies, config

**Files:**
- Create: `.gitignore`, `requirements.txt`, `pytest.ini`, `.env.example`, `rag/__init__.py`, `rag/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Initialize git and virtual environment**

```bash
cd "C:/Users/abd/Desktop/RAG hybrid Search"
git init
python -m venv .venv
# Windows bash:
source .venv/Scripts/activate
# (PowerShell instead: .\.venv\Scripts\Activate.ps1)
python -m pip install --upgrade pip
```

- [ ] **Step 2: Create `.gitignore`**

```gitignore
.venv/
__pycache__/
*.pyc
.env
.chroma/
.pytest_cache/
*.egg-info/
```

- [ ] **Step 3: Create `requirements.txt`**

```
fastapi==0.115.*
uvicorn[standard]==0.32.*
chromadb==1.5.*
sentence-transformers==3.*
groq==0.11.*
python-dotenv==1.*
pytest==8.*
httpx==0.27.*
```

- [ ] **Step 4: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: completes without error (sentence-transformers pulls torch; this is large and may take a few minutes).

- [ ] **Step 5: Create `pytest.ini`**

```ini
[pytest]
testpaths = tests
addopts = -ra
markers =
    live: tests that hit the real Groq API (deselected by default)
```

- [ ] **Step 6: Create `.env.example`**

```
# Copy to .env and fill in. .env is gitignored.
GROQ_API_KEY=your_free_groq_key_here
GROQ_MODEL=llama-3.1-8b-instant
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHROMA_DIR=.chroma
DOCS_DIR=docs/company
CHUNK_SIZE=600
CHUNK_OVERLAP=100
TOP_K=4
```

- [ ] **Step 7: Create `rag/__init__.py`** (empty file)

```python
```

- [ ] **Step 8: Write the failing test** in `tests/test_config.py`

```python
import os
from rag.config import Settings


def test_settings_reads_environment(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("CHUNK_SIZE", "500")
    s = Settings.from_env()
    assert s.groq_api_key == "test-key"
    assert s.chunk_size == 500
    assert s.top_k == 4  # default applied when env var absent


def test_settings_defaults(monkeypatch):
    monkeypatch.delenv("CHUNK_SIZE", raising=False)
    s = Settings.from_env()
    assert s.chunk_size == 600
    assert s.embedding_model == "all-MiniLM-L6-v2"
```

- [ ] **Step 9: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.config'`

- [ ] **Step 10: Implement `rag/config.py`**

```python
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    embedding_model: str
    chroma_dir: str
    docs_dir: str
    chunk_size: int
    chunk_overlap: int
    top_k: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            groq_api_key=os.getenv("GROQ_API_KEY", ""),
            groq_model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
            chroma_dir=os.getenv("CHROMA_DIR", ".chroma"),
            docs_dir=os.getenv("DOCS_DIR", "docs/company"),
            chunk_size=int(os.getenv("CHUNK_SIZE", "600")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "100")),
            top_k=int(os.getenv("TOP_K", "4")),
        )
```

- [ ] **Step 11: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: PASS (2 passed)

- [ ] **Step 12: Commit**

```bash
git add .gitignore requirements.txt pytest.ini .env.example rag/__init__.py rag/config.py tests/test_config.py
git commit -m "chore: project skeleton, deps, and config loader"
```

---

### Task 2: Synthetic company docs corpus

**Files:**
- Create: `docs/company/hr_pto_policy.md`, `docs/company/expense_policy.md`, `docs/company/onboarding.md`, `docs/company/engineering_runbook.md`, `docs/company/security_policy.md`

These five docs cover distinct topics so dense retrieval (and later hybrid search) has genuinely different content to discriminate. Create each with the exact content below.

- [ ] **Step 1: Create `docs/company/hr_pto_policy.md`**

```markdown
# Paid Time Off (PTO) Policy

## Annual Allowance
Full-time employees accrue 20 days of paid time off per calendar year, accrued
monthly at a rate of 1.67 days per month. Part-time employees accrue PTO on a
pro-rated basis according to contracted hours.

## Carryover
Employees may carry over a maximum of 5 unused PTO days into the next calendar
year. Any days beyond 5 are forfeited on January 1st.

## Requesting Time Off
Submit PTO requests through the HR portal at least 10 business days in advance for
absences longer than 3 days. Your manager must approve the request before it is final.

## Sick Leave
Sick leave is separate from PTO. Employees receive 8 paid sick days per year. Sick
days do not carry over and are not paid out on termination.
```

- [ ] **Step 2: Create `docs/company/expense_policy.md`**

```markdown
# Expense Reimbursement Policy

## Submitting Expenses
Submit all expense claims within 30 days of the purchase date using the Finance
portal. Attach an itemized receipt for every expense over 25 USD.

## Travel
Economy airfare is reimbursed for all domestic flights. Business class is permitted
only for international flights longer than 8 hours and requires VP approval in advance.

## Meals
Daily meal allowance while traveling is 60 USD domestic and 80 USD international.
Alcohol is not reimbursable.

## Approval Limits
Expenses up to 500 USD are approved by your direct manager. Expenses between 500 and
5000 USD require director approval. Anything above 5000 USD requires VP approval.
```

- [ ] **Step 3: Create `docs/company/onboarding.md`**

```markdown
# New Employee Onboarding

## First Day
New hires should arrive at 9:30 AM and report to the reception desk. Bring a
government-issued photo ID for verification. Your laptop and access badge will be
ready at your desk.

## Accounts and Access
IT provisions your email and Slack accounts before your start date. Request access to
additional systems through the IT service portal. Multi-factor authentication is
mandatory on all accounts.

## Buddy Program
Every new hire is paired with an onboarding buddy for their first 30 days. Your buddy
answers day-to-day questions and helps you navigate internal tools.

## Probation Period
The standard probation period is 90 days, during which performance is reviewed at the
30, 60, and 90 day marks.
```

- [ ] **Step 4: Create `docs/company/engineering_runbook.md`**

```markdown
# Engineering On-Call Runbook

## On-Call Rotation
The on-call engineer is responsible for responding to production alerts within 15
minutes during business hours and within 30 minutes outside business hours. Rotations
last one week and switch every Monday at 10:00 AM.

## Incident Severity
SEV1 means a full production outage affecting all users; page the engineering manager
immediately. SEV2 means degraded service for some users. SEV3 means a minor issue with
a workaround available.

## Deployments
Production deployments are frozen on Fridays and during company holidays. All deploys
must pass CI and receive one peer approval before merging to the main branch.

## Rollback
To roll back a bad deploy, run the `rollback` pipeline with the last known good build
number. Always announce a rollback in the #incidents channel.
```

- [ ] **Step 5: Create `docs/company/security_policy.md`**

```markdown
# Information Security Policy

## Passwords
Passwords must be at least 14 characters and include letters, numbers, and symbols.
Reuse of the previous 5 passwords is prohibited. Passwords rotate every 180 days.

## Device Security
All company laptops must have full-disk encryption enabled and the screen must lock
automatically after 5 minutes of inactivity. Report lost or stolen devices to security
within 1 hour.

## Data Classification
Data is classified as Public, Internal, Confidential, or Restricted. Confidential and
Restricted data must never be sent over personal email or stored on personal devices.

## Phishing
Never click links in unexpected emails. Report suspected phishing using the "Report
Phishing" button in the email client. Security reviews all reports within 24 hours.
```

- [ ] **Step 6: Commit**

```bash
git add docs/company/
git commit -m "data: synthetic company docs corpus (5 topics)"
```

---

# Phase 1 — Thin Vertical Slice

### Task 3: Data models

**Files:**
- Create: `rag/models.py`
- Test: `tests/test_models.py` (created here, expanded implicitly by later tasks)

- [ ] **Step 1: Write the failing test** in `tests/test_models.py`

```python
from rag.models import Chunk, RetrievedChunk, Answer


def test_chunk_holds_text_and_metadata():
    c = Chunk(id="onboarding.md::0", text="hello", source="onboarding.md",
              title="Onboarding", chunk_index=0)
    assert c.id == "onboarding.md::0"
    assert c.chunk_index == 0


def test_retrieved_chunk_pairs_chunk_with_score():
    c = Chunk(id="a::0", text="x", source="a", title="A", chunk_index=0)
    rc = RetrievedChunk(chunk=c, score=0.9)
    assert rc.score == 0.9
    assert rc.chunk.text == "x"


def test_answer_holds_text_and_sources():
    a = Answer(text="The answer is 20 days.", sources=["hr_pto_policy.md"])
    assert "20 days" in a.text
    assert a.sources == ["hr_pto_policy.md"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.models'`

- [ ] **Step 3: Implement `rag/models.py`**

```python
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    source: str
    title: str
    chunk_index: int


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[str] = field(default_factory=list)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_models.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/models.py tests/test_models.py
git commit -m "feat: core data models (Chunk, RetrievedChunk, Answer)"
```

---

### Task 4: Chunker

**Files:**
- Create: `rag/chunker.py`
- Test: `tests/test_chunker.py`

The chunker splits text into overlapping windows by character count, producing stable
IDs of the form `<source>::<index>`.

- [ ] **Step 1: Write the failing test** in `tests/test_chunker.py`

```python
from rag.chunker import Chunker


def test_short_text_is_single_chunk():
    chunks = Chunker(chunk_size=100, overlap=20).split(
        text="short text", source="a.md", title="A")
    assert len(chunks) == 1
    assert chunks[0].id == "a.md::0"
    assert chunks[0].text == "short text"


def test_long_text_splits_with_overlap():
    text = "x" * 250
    chunks = Chunker(chunk_size=100, overlap=20).split(
        text=text, source="a.md", title="A")
    # step = 100 - 20 = 80 -> windows start at 0, 80, 160, 240
    assert [c.chunk_index for c in chunks] == [0, 1, 2, 3]
    assert chunks[0].text == "x" * 100
    assert len(chunks[-1].text) == 10  # remaining chars at offset 240


def test_ids_are_stable_and_unique():
    chunks = Chunker(chunk_size=50, overlap=10).split(
        text="y" * 120, source="b.md", title="B")
    ids = [c.id for c in chunks]
    assert ids == sorted(set(ids), key=ids.index)  # no duplicates, in order
    assert all(c.id.startswith("b.md::") for c in chunks)


def test_overlap_must_be_less_than_size():
    import pytest
    with pytest.raises(ValueError):
        Chunker(chunk_size=50, overlap=50)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_chunker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.chunker'`

- [ ] **Step 3: Implement `rag/chunker.py`**

```python
from rag.models import Chunk


class Chunker:
    def __init__(self, chunk_size: int, overlap: int):
        if overlap >= chunk_size:
            raise ValueError("overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.overlap = overlap

    def split(self, text: str, source: str, title: str) -> list[Chunk]:
        text = text.strip()
        if not text:
            return []
        step = self.chunk_size - self.overlap
        chunks: list[Chunk] = []
        index = 0
        start = 0
        while start < len(text):
            window = text[start:start + self.chunk_size]
            chunks.append(Chunk(
                id=f"{source}::{index}",
                text=window,
                source=source,
                title=title,
                chunk_index=index,
            ))
            index += 1
            start += step
        return chunks
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_chunker.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/chunker.py tests/test_chunker.py
git commit -m "feat: character-window chunker with overlap and stable IDs"
```

---

### Task 5: Loader

**Files:**
- Create: `rag/loader.py`
- Test: `tests/test_loader.py`

The loader reads `.md` files from a directory and returns `(text, source, title)`
tuples. Title = first markdown H1 if present, else the filename.

- [ ] **Step 1: Write the failing test** in `tests/test_loader.py`

```python
from rag.loader import load_documents


def test_loads_markdown_files(tmp_path):
    (tmp_path / "a.md").write_text("# Title A\n\nbody a", encoding="utf-8")
    (tmp_path / "b.md").write_text("no heading here", encoding="utf-8")
    docs = sorted(load_documents(str(tmp_path)), key=lambda d: d.source)
    assert len(docs) == 2
    assert docs[0].source == "a.md"
    assert docs[0].title == "Title A"
    assert docs[1].title == "b.md"  # falls back to filename


def test_ignores_non_markdown(tmp_path):
    (tmp_path / "a.md").write_text("# A\nx", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")
    docs = load_documents(str(tmp_path))
    assert [d.source for d in docs] == ["a.md"]


def test_skips_unreadable_file_without_crashing(tmp_path):
    (tmp_path / "good.md").write_text("# Good\nok", encoding="utf-8")
    # a directory named like a markdown file should be skipped, not crash
    (tmp_path / "weird.md").mkdir()
    docs = load_documents(str(tmp_path))
    assert [d.source for d in docs] == ["good.md"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_loader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.loader'`

- [ ] **Step 3: Implement `rag/loader.py`**

```python
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class LoadedDoc:
    text: str
    source: str
    title: str


def _extract_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def load_documents(directory: str) -> list[LoadedDoc]:
    docs: list[LoadedDoc] = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            # skip unreadable files instead of crashing the batch
            continue
        docs.append(LoadedDoc(text=text, source=name,
                              title=_extract_title(text, name)))
    return docs
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_loader.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/loader.py tests/test_loader.py
git commit -m "feat: markdown loader with title extraction and error skipping"
```

---

### Task 6: Embedder (interface + real impl + fake)

**Files:**
- Create: `rag/embedder.py`
- Create/Modify: `tests/conftest.py`
- Test: `tests/test_embedder.py`

`Embedder` is a `Protocol` with `embed(texts) -> list[list[float]]`. The real impl wraps
sentence-transformers. The fake (in `conftest.py`) is deterministic and offline.

- [ ] **Step 1: Create the fake embedder + shared fixtures** in `tests/conftest.py`

```python
import hashlib
import pytest
from rag.models import Chunk


class FakeEmbedder:
    """Deterministic, offline embedder for tests. Maps text -> a small vector
    derived from a hash so identical text yields identical vectors and similar
    text is not required to be similar (tests use exact-match retrieval)."""
    dim = 8

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for t in texts:
            h = hashlib.sha256(t.encode("utf-8")).digest()
            vectors.append([b / 255.0 for b in h[: self.dim]])
        return vectors


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


@pytest.fixture
def sample_chunks():
    return [
        Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
              source="hr.md", title="PTO", chunk_index=0),
        Chunk(id="exp::0", text="Submit expense claims within 30 days.",
              source="exp.md", title="Expenses", chunk_index=0),
        Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
              source="sec.md", title="Security", chunk_index=0),
    ]
```

- [ ] **Step 2: Write the failing test** in `tests/test_embedder.py`

```python
def test_fake_embedder_is_deterministic(fake_embedder):
    a = fake_embedder.embed(["hello"])
    b = fake_embedder.embed(["hello"])
    assert a == b
    assert len(a[0]) == fake_embedder.dim


def test_real_embedder_returns_vectors_of_consistent_length():
    # This loads the local model; it is offline after first download.
    from rag.embedder import SentenceTransformerEmbedder
    emb = SentenceTransformerEmbedder("all-MiniLM-L6-v2")
    vecs = emb.embed(["hello world", "another sentence"])
    assert len(vecs) == 2
    assert len(vecs[0]) == len(vecs[1]) > 0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_embedder.py -v`
Expected: FAIL — `test_real_embedder...` fails with `ModuleNotFoundError: No module named 'rag.embedder'` (the fake test passes).

- [ ] **Step 4: Implement `rag/embedder.py`**

```python
from typing import Protocol


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        # imported lazily so the dependency is only needed when used
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_embedder.py -v`
Expected: PASS (2 passed). First run downloads the model (~80 MB); subsequent runs are offline.

- [ ] **Step 6: Commit**

```bash
git add rag/embedder.py tests/conftest.py tests/test_embedder.py
git commit -m "feat: Embedder protocol, sentence-transformers impl, fake embedder"
```

---

### Task 7: VectorStore (interface + in-memory + Chroma)

**Files:**
- Create: `rag/vector_store.py`
- Test: `tests/test_vector_store.py`

`VectorStore` is a `Protocol` with `add(chunks, embeddings)` and
`query(embedding, k) -> list[RetrievedChunk]`. `InMemoryVectorStore` (cosine similarity)
is used in tests and as a reference; `ChromaVectorStore` is the real persistent impl.

- [ ] **Step 1: Write the failing test** in `tests/test_vector_store.py`

```python
from rag.vector_store import InMemoryVectorStore


def test_in_memory_returns_most_similar_first(sample_chunks):
    store = InMemoryVectorStore()
    embeddings = [
        [1.0, 0.0, 0.0],   # hr
        [0.0, 1.0, 0.0],   # exp
        [0.0, 0.0, 1.0],   # sec
    ]
    store.add(sample_chunks, embeddings)
    results = store.query([0.9, 0.1, 0.0], k=2)
    assert results[0].chunk.id == "hr::0"
    assert len(results) == 2
    assert results[0].score >= results[1].score


def test_query_on_empty_store_returns_empty():
    store = InMemoryVectorStore()
    assert store.query([1.0, 0.0, 0.0], k=3) == []


def test_chroma_store_roundtrip(tmp_path, sample_chunks):
    from rag.vector_store import ChromaVectorStore
    store = ChromaVectorStore(persist_dir=str(tmp_path), collection="test")
    embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    store.add(sample_chunks, embeddings)
    results = store.query([1.0, 0.0, 0.0], k=1)
    assert results[0].chunk.id == "hr::0"
    assert results[0].chunk.source == "hr.md"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_vector_store.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.vector_store'`

- [ ] **Step 3: Implement `rag/vector_store.py`**

```python
import math
from typing import Protocol
from rag.models import Chunk, RetrievedChunk


class VectorStore(Protocol):
    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        ...

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        ...


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class InMemoryVectorStore:
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._embeddings: list[list[float]] = []

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        self._chunks.extend(chunks)
        self._embeddings.extend(embeddings)

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        scored = [
            RetrievedChunk(chunk=c, score=_cosine(embedding, e))
            for c, e in zip(self._chunks, self._embeddings)
        ]
        scored.sort(key=lambda rc: rc.score, reverse=True)
        return scored[:k]


class ChromaVectorStore:
    def __init__(self, persist_dir: str, collection: str = "docs"):
        import chromadb
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=collection, metadata={"hnsw:space": "cosine"})

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        self._collection.add(
            ids=[c.id for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=[{"source": c.source, "title": c.title,
                        "chunk_index": c.chunk_index} for c in chunks],
        )

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        res = self._collection.query(query_embeddings=[embedding], n_results=k)
        ids = res["ids"][0]
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]
        out: list[RetrievedChunk] = []
        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            chunk = Chunk(id=cid, text=doc, source=meta["source"],
                          title=meta["title"], chunk_index=meta["chunk_index"])
            # chroma returns cosine distance; convert to similarity score
            out.append(RetrievedChunk(chunk=chunk, score=1.0 - dist))
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_vector_store.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/vector_store.py tests/test_vector_store.py
git commit -m "feat: VectorStore protocol, in-memory impl, ChromaDB impl"
```

---

### Task 8: Retriever (dense-only)

**Files:**
- Create: `rag/retriever.py`
- Test: `tests/test_retriever.py`

The retriever embeds the query then asks the vector store for the top-k chunks. (Hybrid
BM25 fusion is Phase 2 — this is dense-only.)

- [ ] **Step 1: Write the failing test** in `tests/test_retriever.py`

```python
from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    """Maps known queries/chunks to fixed vectors so retrieval is deterministic."""
    def embed(self, texts):
        table = {
            "how much pto": [1.0, 0.0, 0.0],
            "Employees accrue 20 days of PTO per year.": [1.0, 0.0, 0.0],
            "Submit expense claims within 30 days.": [0.0, 1.0, 0.0],
        }
        return [table[t] for t in texts]


def test_retriever_returns_top_k_for_query():
    chunks = [
        Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
              source="hr.md", title="PTO", chunk_index=0),
        Chunk(id="exp::0", text="Submit expense claims within 30 days.",
              source="exp.md", title="Expenses", chunk_index=0),
    ]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)

    results = retriever.retrieve("how much pto")
    assert len(results) == 1
    assert results[0].chunk.source == "hr.md"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_retriever.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.retriever'`

- [ ] **Step 3: Implement `rag/retriever.py`**

```python
from rag.embedder import Embedder
from rag.vector_store import VectorStore
from rag.models import RetrievedChunk


class Retriever:
    def __init__(self, embedder: Embedder, store: VectorStore, top_k: int = 4):
        self._embedder = embedder
        self._store = store
        self._top_k = top_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        query_vec = self._embedder.embed([query])[0]
        return self._store.query(query_vec, k=self._top_k)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_retriever.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/retriever.py tests/test_retriever.py
git commit -m "feat: dense-only retriever over embedder + vector store"
```

---

### Task 9: Citations

**Files:**
- Create: `rag/citations.py`
- Test: `tests/test_citations.py`

The generator (Task 10) will be prompted to cite sources as `[1]`, `[2]`, ... where the
number is the 1-based position of the chunk in the context list. `citations.py` maps the
markers that actually appear in the answer back to their source filenames.

- [ ] **Step 1: Write the failing test** in `tests/test_citations.py`

```python
from rag.citations import extract_cited_sources
from rag.models import Chunk, RetrievedChunk


def _rc(source, idx):
    return RetrievedChunk(
        chunk=Chunk(id=f"{source}::{idx}", text="t", source=source,
                    title=source, chunk_index=idx), score=1.0)


def test_extracts_sources_for_markers_present():
    context = [_rc("hr.md", 0), _rc("exp.md", 0), _rc("sec.md", 0)]
    answer = "You get 20 days [1]. Submit expenses within 30 days [2]."
    assert extract_cited_sources(answer, context) == ["hr.md", "exp.md"]


def test_deduplicates_and_ignores_out_of_range_markers():
    context = [_rc("hr.md", 0)]
    answer = "PTO is 20 days [1][1]. Ignore this [5]."
    assert extract_cited_sources(answer, context) == ["hr.md"]


def test_no_markers_returns_empty():
    context = [_rc("hr.md", 0)]
    assert extract_cited_sources("No citation here.", context) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_citations.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.citations'`

- [ ] **Step 3: Implement `rag/citations.py`**

```python
import re
from rag.models import RetrievedChunk

_MARKER = re.compile(r"\[(\d+)\]")


def extract_cited_sources(answer: str, context: list[RetrievedChunk]) -> list[str]:
    sources: list[str] = []
    seen: set[str] = set()
    for match in _MARKER.finditer(answer):
        pos = int(match.group(1))
        if 1 <= pos <= len(context):
            src = context[pos - 1].chunk.source
            if src not in seen:
                seen.add(src)
                sources.append(src)
    return sources
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_citations.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/citations.py tests/test_citations.py
git commit -m "feat: citation extraction from numbered markers"
```

---

### Task 10: Generator (interface + prompt builder + fake + Groq)

**Files:**
- Create: `rag/generator.py`
- Modify: `tests/conftest.py` (add `FakeGenerator`)
- Test: `tests/test_generator.py`

`Generator` is a `Protocol` with `generate(question, context) -> str`. The fake returns a
canned grounded answer. `build_prompt` is a pure function (testable). `GroqGenerator`
calls the Groq API and is NEVER exercised in default tests.

- [ ] **Step 1: Add `FakeGenerator`** to `tests/conftest.py` (append)

```python
class FakeGenerator:
    """Offline generator. Echoes the first context item with a [1] citation, or
    refuses if there is no context."""
    def generate(self, question: str, context) -> str:
        if not context:
            return "I don't have information on that."
        return f"Based on the docs: {context[0].chunk.text} [1]"


@pytest.fixture
def fake_generator():
    return FakeGenerator()
```

- [ ] **Step 2: Write the failing test** in `tests/test_generator.py`

```python
from rag.generator import build_prompt, REFUSAL
from rag.models import Chunk, RetrievedChunk


def _rc(source, text, idx=0):
    return RetrievedChunk(
        chunk=Chunk(id=f"{source}::{idx}", text=text, source=source,
                    title=source, chunk_index=idx), score=1.0)


def test_build_prompt_numbers_sources_and_includes_question():
    ctx = [_rc("hr.md", "20 days PTO"), _rc("exp.md", "30 day expenses")]
    prompt = build_prompt("How much PTO?", ctx)
    assert "[1]" in prompt and "20 days PTO" in prompt
    assert "[2]" in prompt and "30 day expenses" in prompt
    assert "How much PTO?" in prompt


def test_build_prompt_instructs_grounding_and_refusal():
    prompt = build_prompt("q", [_rc("a.md", "text")])
    assert REFUSAL in prompt  # the refusal phrase is part of the instruction


def test_fake_generator_refuses_without_context(fake_generator):
    assert fake_generator.generate("q", []) == "I don't have information on that."
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_generator.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.generator'`

- [ ] **Step 4: Implement `rag/generator.py`**

```python
from typing import Protocol
from rag.models import RetrievedChunk

REFUSAL = "I don't have information on that."

_SYSTEM = (
    "You are a helpful assistant answering questions about a company's internal "
    "documentation. Answer ONLY using the numbered sources provided. Cite the "
    "sources you use with bracketed numbers like [1] or [2] immediately after the "
    f'relevant statement. If the sources do not contain the answer, reply exactly: "{REFUSAL}"'
)


class Generator(Protocol):
    def generate(self, question: str, context: list[RetrievedChunk]) -> str:
        ...


def build_prompt(question: str, context: list[RetrievedChunk]) -> str:
    lines = [_SYSTEM, "", "Sources:"]
    for i, rc in enumerate(context, start=1):
        lines.append(f"[{i}] ({rc.chunk.source}) {rc.chunk.text}")
    lines += ["", f"Question: {question}", "", "Answer:"]
    return "\n".join(lines)


class GroqGenerator:
    def __init__(self, api_key: str, model: str = "llama-3.1-8b-instant"):
        from groq import Groq
        if not api_key:
            raise ValueError("GROQ_API_KEY is not set")
        self._client = Groq(api_key=api_key)
        self._model = model

    def generate(self, question: str, context: list[RetrievedChunk]) -> str:
        if not context:
            return REFUSAL
        prompt = build_prompt(question, context)
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        return resp.choices[0].message.content.strip()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_generator.py -v`
Expected: PASS (3 passed)

- [ ] **Step 6: Commit**

```bash
git add rag/generator.py tests/conftest.py tests/test_generator.py
git commit -m "feat: Generator protocol, grounded prompt builder, fake + Groq impls"
```

---

### Task 11: QueryService pipeline

**Files:**
- Create: `rag/pipeline.py`
- Test: `tests/test_pipeline.py`

`QueryService` wires retriever + generator + citation extraction into one `answer()` call
returning an `Answer`. It is what the API calls.

- [ ] **Step 1: Write the failing test** in `tests/test_pipeline.py`

```python
from rag.pipeline import QueryService
from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    def embed(self, texts):
        table = {
            "pto?": [1.0, 0.0],
            "Employees accrue 20 days of PTO.": [1.0, 0.0],
        }
        return [table[t] for t in texts]


def _build_service(generator):
    chunks = [Chunk(id="hr::0", text="Employees accrue 20 days of PTO.",
                    source="hr.md", title="PTO", chunk_index=0)]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)
    return QueryService(retriever=retriever, generator=generator)


def test_answer_includes_text_and_sources(fake_generator):
    service = _build_service(fake_generator)
    answer = service.answer("pto?")
    assert "20 days" in answer.text
    assert answer.sources == ["hr.md"]  # FakeGenerator cites [1] -> hr.md
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.pipeline'`

- [ ] **Step 3: Implement `rag/pipeline.py`**

```python
from rag.retriever import Retriever
from rag.generator import Generator
from rag.citations import extract_cited_sources
from rag.models import Answer


class QueryService:
    def __init__(self, retriever: Retriever, generator: Generator):
        self._retriever = retriever
        self._generator = generator

    def answer(self, question: str) -> Answer:
        context = self._retriever.retrieve(question)
        text = self._generator.generate(question, context)
        sources = extract_cited_sources(text, context)
        return Answer(text=text, sources=sources)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_pipeline.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/pipeline.py tests/test_pipeline.py
git commit -m "feat: QueryService orchestrating retrieve -> generate -> cite"
```

---

### Task 12: Ingestion entrypoint

**Files:**
- Create: `rag/ingest.py`
- Test: `tests/test_ingest.py`

`ingest_documents` loads → chunks → embeds → stores. It takes its dependencies as
arguments so it can be tested with fakes, and `main()` wires the real ones from settings.

- [ ] **Step 1: Write the failing test** in `tests/test_ingest.py`

```python
from rag.ingest import ingest_documents
from rag.vector_store import InMemoryVectorStore
from rag.chunker import Chunker


def test_ingest_loads_chunks_embeds_and_stores(tmp_path, fake_embedder):
    (tmp_path / "hr.md").write_text("# PTO\n" + "word " * 300, encoding="utf-8")
    store = InMemoryVectorStore()
    count = ingest_documents(
        docs_dir=str(tmp_path),
        chunker=Chunker(chunk_size=200, overlap=40),
        embedder=fake_embedder,
        store=store,
    )
    assert count > 1  # long doc produced multiple chunks
    results = store.query(fake_embedder.embed(["anything"])[0], k=5)
    assert len(results) >= 1
    assert results[0].chunk.source == "hr.md"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ingest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.ingest'`

- [ ] **Step 3: Implement `rag/ingest.py`**

```python
from rag.loader import load_documents
from rag.chunker import Chunker
from rag.embedder import Embedder
from rag.vector_store import VectorStore


def ingest_documents(docs_dir: str, chunker: Chunker, embedder: Embedder,
                     store: VectorStore) -> int:
    all_chunks = []
    for doc in load_documents(docs_dir):
        all_chunks.extend(chunker.split(doc.text, doc.source, doc.title))
    if not all_chunks:
        return 0
    embeddings = embedder.embed([c.text for c in all_chunks])
    store.add(all_chunks, embeddings)
    return len(all_chunks)


def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.vector_store import ChromaVectorStore

    settings = Settings.from_env()
    chunker = Chunker(settings.chunk_size, settings.chunk_overlap)
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    count = ingest_documents(settings.docs_dir, chunker, embedder, store)
    print(f"Ingested {count} chunks from {settings.docs_dir} into {settings.chroma_dir}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ingest.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add rag/ingest.py tests/test_ingest.py
git commit -m "feat: ingestion pipeline (load -> chunk -> embed -> store) + CLI"
```

---

### Task 13: FastAPI app

**Files:**
- Create: `rag/api.py`
- Test: `tests/test_api.py`

The API exposes `/health`, `/query`. `QueryService` is provided via FastAPI dependency
injection so tests can override it with a fake-backed service (no model load, no Groq).

> **Scope note (spec deviation, intentional):** The design lists an `/ingest` HTTP
> endpoint. For the Phase 1 vertical slice, ingestion is exposed as a CLI
> (`python -m rag.ingest`, Task 12) instead — it's simpler, runs offline, and keeps the
> API focused on the query path. The HTTP `/ingest` endpoint is deferred to a later phase
> (it pairs naturally with auth in Phase 7 so re-indexing isn't unauthenticated).

- [ ] **Step 1: Write the failing test** in `tests/test_api.py`

```python
from fastapi.testclient import TestClient
from rag.api import app, get_query_service
from rag.pipeline import QueryService
from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    def embed(self, texts):
        table = {"pto?": [1.0, 0.0], "Employees accrue 20 days of PTO.": [1.0, 0.0]}
        return [table.get(t, [0.0, 1.0]) for t in texts]


def _build_fake_service(generator):
    chunks = [Chunk(id="hr::0", text="Employees accrue 20 days of PTO.",
                    source="hr.md", title="PTO", chunk_index=0)]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)
    return QueryService(retriever=retriever, generator=generator)


def test_health_ok():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}


def test_query_returns_answer_and_sources(fake_generator):
    service = _build_fake_service(fake_generator)  # fake_generator from conftest
    app.dependency_overrides[get_query_service] = lambda: service
    client = TestClient(app)
    resp = client.post("/query", json={"question": "pto?"})
    app.dependency_overrides.clear()
    assert resp.status_code == 200
    body = resp.json()
    assert "20 days" in body["answer"]
    assert body["sources"] == ["hr.md"]


def test_query_rejects_empty_question():
    client = TestClient(app)
    resp = client.post("/query", json={"question": "  "})
    assert resp.status_code == 422
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rag.api'`

- [ ] **Step 3: Implement `rag/api.py`**

```python
from functools import lru_cache
from fastapi import FastAPI, Depends
from pydantic import BaseModel, field_validator

from rag.config import Settings
from rag.pipeline import QueryService
from rag.retriever import Retriever
from rag.embedder import SentenceTransformerEmbedder
from rag.vector_store import ChromaVectorStore
from rag.generator import GroqGenerator

app = FastAPI(title="RAG Hybrid Search")


class QueryRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("question must not be empty")
        return v.strip()


class QueryResponse(BaseModel):
    answer: str
    sources: list[str]


@lru_cache
def get_query_service() -> QueryService:
    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    retriever = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    generator = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    return QueryService(retriever=retriever, generator=generator)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest,
          service: QueryService = Depends(get_query_service)) -> QueryResponse:
    answer = service.answer(req.question)
    return QueryResponse(answer=answer.text, sources=answer.sources)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full suite to confirm everything is green and offline**

Run: `pytest -v`
Expected: ALL PASS, with no network calls (Groq untouched).

- [ ] **Step 6: Commit**

```bash
git add rag/api.py tests/test_api.py
git commit -m "feat: FastAPI app with /health and /query (DI-overridable service)"
```

---

### Task 14: Gated live Groq test, README, manual end-to-end run

**Files:**
- Create: `tests/integration/__init__.py`, `tests/integration/test_groq_live.py`
- Create: `README.md`

- [ ] **Step 1: Create `tests/integration/__init__.py`** (empty)

```python
```

- [ ] **Step 2: Create the gated live test** in `tests/integration/test_groq_live.py`

```python
import os
import pytest
from rag.config import Settings
from rag.generator import GroqGenerator
from rag.models import Chunk, RetrievedChunk

pytestmark = pytest.mark.live

RUN = os.getenv("RUN_GROQ_LIVE") == "1"


@pytest.mark.skipif(not RUN, reason="set RUN_GROQ_LIVE=1 to run the real Groq call")
def test_groq_generates_grounded_answer():
    settings = Settings.from_env()
    gen = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    ctx = [RetrievedChunk(
        chunk=Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
                    source="hr.md", title="PTO", chunk_index=0), score=1.0)]
    answer = gen.generate("How many PTO days do employees get?", ctx)
    assert "20" in answer
```

- [ ] **Step 3: Verify the live test is deselected by default**

Run: `pytest -v`
Expected: the live test shows as SKIPPED (or deselected); zero Groq calls. Default suite stays green.

- [ ] **Step 4: Create `README.md`**

````markdown
# RAG Hybrid Search Over Internal Docs

A learning-first, production-style Retrieval-Augmented Generation system. Phase 1
delivers a working vertical slice: ingest markdown docs, embed locally, store in
ChromaDB, retrieve top-k chunks, and generate a grounded, cited answer via Groq.

## Setup

```bash
python -m venv .venv
source .venv/Scripts/activate   # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env            # then put your free Groq key in .env
```

## Ingest the docs

```bash
python -m rag.ingest
```

## Run the API

```bash
uvicorn rag.api:app --reload
# then in another shell:
curl -X POST localhost:8000/query -H "content-type: application/json" \
  -d '{"question":"How many PTO days do employees get?"}'
```

## Tests

```bash
pytest                 # full offline suite (no API calls)
RUN_GROQ_LIVE=1 pytest -m live   # the single real-Groq integration test
```
````

- [ ] **Step 5: Manual end-to-end verification** (the real proof it works)

```bash
# ensure .env has a valid GROQ_API_KEY
python -m rag.ingest
# expect: "Ingested N chunks from docs/company into .chroma"
uvicorn rag.api:app --port 8000 &
curl -X POST localhost:8000/query -H "content-type: application/json" \
  -d '{"question":"How many PTO days do employees get?"}'
```
Expected: JSON with an `answer` mentioning ~20 days and `sources` containing
`hr_pto_policy.md`. Try `"What is the password policy?"` and confirm it cites
`security_policy.md`. Try an off-topic question (`"What is the stock price?"`) and
confirm it returns the refusal and empty/irrelevant sources.

- [ ] **Step 6: Commit**

```bash
git add tests/integration/ README.md
git commit -m "test: gated live Groq integration test; docs: README and run guide"
```

---

## Definition of Done (Phase 0 + Phase 1)

- `pytest` is fully green and makes zero network calls.
- `python -m rag.ingest` populates ChromaDB from `docs/company/`.
- `POST /query` returns a grounded answer with correct source citations for in-corpus
  questions, and the refusal for out-of-corpus questions.
- Code is organized into single-responsibility modules behind the three swap-ready
  interfaces (`Embedder`, `VectorStore`, `Generator`).

## What's next (later plans)
- **Phase 2:** BM25 `KeywordIndex` + RRF fusion in `Retriever` (hybrid search).
- **Phase 3:** evaluation harness (recall@k, MRR, citation correctness).
- **Phase 4:** Angular UI + structured logging + Prometheus metrics.
- **Phase 5–6:** Docker baseline → local Kubernetes (swap Chroma→Qdrant).
- **Phase 7:** API-key auth.
```
