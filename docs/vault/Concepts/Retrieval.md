---
tags: [concept, phase-1]
code: rag/retriever.py
anki: "RAG Bootcamp::Phase 1"
---

# Retrieval

## What it is
Retrieval is the stage that takes a user's query and fetches the most relevant chunks from the knowledge base. The `Retriever` class in this codebase handles the dense (vector) side of the search: it embeds the query string into a vector using the injected `Embedder`, then calls `store.query(query_vec, k=self._top_k)` on the `VectorStore` to get the top-k chunks by cosine similarity. The class is initialised with an `Embedder`, a `VectorStore`, and a `top_k` parameter (defaulting to 4), making it easy to test by injecting mock implementations.

## Why / when it matters
Retrieval is the quality bottleneck for the entire RAG pipeline: if the wrong chunks are fetched, the generator has no chance of producing a correct answer. The `Retriever` class only covers dense retrieval; the target hybrid design also runs BM25 keyword search in parallel (via `KeywordIndex`), and the two result lists are merged at the next stage by Fusion (RRF) — however, the wired pipeline (`rag/pipeline.py`, `rag/api.py`) currently uses dense retrieval only; hybrid fusion is the next integration step. Keeping `Retriever` focused on a single responsibility — embed and query — makes it easier to swap the underlying model or store. The `top_k` setting is a key tuning knob: higher values improve recall (fewer missed relevant chunks) but push more noise into the generation prompt.

## How it connects
- Upstream: [[Vector Store (ANN)]], [[Keyword Index (BM25)]] (runs in parallel with dense retrieval, not consumed inside `Retriever` — the two lists are merged at [[Fusion (RRF)]])
- Downstream: [[Fusion (RRF)]]
- Related: [[Hybrid Search]]

## In this codebase
- [rag/retriever.py](../../rag/retriever.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
