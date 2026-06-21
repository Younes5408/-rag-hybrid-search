---
tags: [concept, phase-1]
code: rag/keyword_index.py
anki: "RAG Bootcamp::Phase 1"
---

# Keyword Index (BM25)

## What it is
A keyword index enables sparse, term-based search — finding chunks that contain the same words as the query, weighted by how rare and relevant those words are. BM25 (Best Match 25) is the standard ranking formula used by search engines like Elasticsearch. In this codebase, `KeywordIndex` takes a list of `Chunk` objects at construction time, tokenizes each chunk's text using a simple regex that extracts lowercase alphanumeric tokens, and builds a `BM25Okapi` index from the `rank-bm25` library. At search time, `search(query, k)` tokenizes the query the same way, scores every chunk with BM25's formula (which accounts for term frequency, document length, and corpus-wide rarity), and returns the top-k results as `RetrievedChunk` objects.

## Why / when it matters
Dense (vector) search is excellent at semantic matching but can miss exact keywords — an important product name, a version number, a rare technical term. BM25 keyword search has the opposite strength: it nails exact matches and rare terms but fails when the query and document use different words for the same idea. Together, both signals are stronger than either alone — which is why this codebase combines them using Reciprocal Rank Fusion. One important constraint: the `KeywordIndex` is built at ingestion time over a fixed list of chunks; there is no incremental add, so new documents require rebuilding the index.

## How it connects
- Upstream: [[Chunking]]
- Downstream: [[Retrieval]]
- Related: [[Hybrid Search]]

## In this codebase
- [rag/keyword_index.py](../../rag/keyword_index.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
