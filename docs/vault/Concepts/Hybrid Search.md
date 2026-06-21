---
tags: [concept, phase-1]
code:
anki: "RAG Bootcamp::Phase 1"
---

# Hybrid Search

## What it is

Hybrid search means running two different retrieval strategies over the same document corpus at the same time and then merging their results into a single ranked list. In this project the two strategies are **dense retrieval** — embedding the query into a vector and finding the nearest neighbours in a vector store — and **sparse retrieval** — scoring documents with BM25, a classic keyword-frequency algorithm that counts exact term matches. Each strategy produces its own ranked list of chunk IDs. Those lists are then merged by Reciprocal Rank Fusion (RRF): every chunk gets a score equal to the sum of `1 / (k + rank)` across all lists it appears in (where `k = 60` smooths out top-rank dominance), and the chunks are re-sorted by that combined score. Because RRF uses only rank positions — not raw similarity or BM25 scores — it sidesteps the problem of the two retrieval methods producing numbers on incompatible scales.

## Why / when it matters

Dense (vector) retrieval is excellent at matching by *meaning*: a query about "server crashes" will still surface a chunk that talks about "system failures" even if no words overlap. The weakness is that compressing a whole chunk into a single embedding vector blurs rare, precise tokens. An error code like `SEV1`, a product model number, or a technical acronym carries very little weight in a 384-dimensional average (the size of the `all-MiniLM-L6-v2` vectors this project uses) — it gets "washed out" by the surrounding context. BM25 has the opposite profile: it is indifferent to semantics but gives exact-token matches a very strong signal, so that same `SEV1` code would push a matching chunk straight to the top. Neither strategy dominates the other across all queries. Hybrid search lets them cover each other's blind spots: for meaning-heavy queries the dense results lead; for precise-term queries BM25 rescues chunks the embeddings would have buried. RRF is the practical glue that makes merging cheap — no calibration, no shared score space, just ranks.

## How it connects

- Combines: [[Embeddings]], [[Vector Store (ANN)]], [[Keyword Index (BM25)]]
- Merged by: [[Fusion (RRF)]]
- Consumed by: [[Retrieval]]

## In this codebase

> **Status:** Hybrid search is the target architecture. The BM25 (`rag/keyword_index.py`) and RRF fusion (`rag/fusion.py`) pieces are implemented and unit-tested, but they are not yet wired into the running pipeline. The live query path (`rag/pipeline.py`, `rag/api.py`) currently runs dense retrieval only; wiring in the sparse leg and fusion is the next integration step.

- [rag/retriever.py](../../rag/retriever.py) — dense retrieval leg: embeds the query with `Embedder`, then calls `VectorStore.query()` to get the top-k nearest-neighbour chunks. This is the vector half of hybrid search.
- [rag/fusion.py](../../rag/fusion.py) — implements `reciprocal_rank_fusion(ranked_lists, k=60)`: takes any number of ranked lists of doc IDs and returns a single merged ranking using the `1 / (k + rank)` formula. The docstring explicitly notes that using rank position avoids normalising incompatible score scales (cosine similarity vs BM25).

## Anki questions

- (placeholder — mirror question-side prompts here once pushed)
