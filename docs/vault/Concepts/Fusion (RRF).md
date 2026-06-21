---
tags: [concept, phase-1]
code: rag/fusion.py
anki: "RAG Bootcamp::Phase 1"
---

# Fusion (RRF)

## What it is
Fusion combines the ranked results from multiple retrieval systems (dense vector search and BM25 keyword search) into a single unified ranking. This codebase implements Reciprocal Rank Fusion (RRF): for each document, it sums `1 / (k + rank)` across all input ranked lists, where `rank` is the document's 1-based position in that list and `k` is a smoothing constant (default 60). Documents that appear near the top of several lists accumulate high scores; documents that appear in only one list score lower. The function `reciprocal_rank_fusion(ranked_lists, k)` takes a list of lists of document IDs and returns a sorted list of `(doc_id, rrf_score)` tuples.

## Why / when it matters
Dense and sparse retrieval each have blind spots: vector search may miss exact keywords, and BM25 may miss semantically similar but lexically different phrases. RRF is an elegant solution because it works purely on rank positions, not raw scores — so there is no need to normalise the wildly different scales of cosine similarity (roughly 0 to 1) and BM25 scores (unbounded). The constant `k=60` softens the advantage of the very top position, preventing any single result from dominating just because it ranked #1 in one list. RRF consistently outperforms simple score averaging in practice and is used in production systems like Elasticsearch's hybrid search mode.

## How it connects
- Upstream: [[Retrieval]]
- Downstream: [[Generation]]
- Related: [[Hybrid Search]]

## In this codebase
`reciprocal_rank_fusion` is implemented in `rag/fusion.py` and is covered by unit tests, but it is not yet called by the live query pipeline — wiring it in is the next integration step (the current pipeline runs dense-only).

- [rag/fusion.py](../../rag/fusion.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
