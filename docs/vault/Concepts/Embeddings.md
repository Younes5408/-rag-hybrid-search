---
tags: [concept, phase-1]
code: rag/embedder.py
anki: "RAG Bootcamp::Phase 1"
---

# Embeddings

## What it is
Embeddings convert text into dense numerical vectors (lists of floating-point numbers) that capture semantic meaning. Similar sentences end up with vectors that are close together in high-dimensional space, even if they use different words. In this codebase, the `Embedder` protocol defines a single method `embed(texts) -> list[list[float]]`. The concrete implementation, `SentenceTransformerEmbedder`, wraps the `sentence-transformers` library and uses the `all-MiniLM-L6-v2` model by default. It calls `encode()` with `normalize_embeddings=True`, which scales every output vector to unit length — a prerequisite for cosine similarity to work correctly downstream.

## Why / when it matters
Without embeddings, you can only match documents by exact keywords. Embeddings let the system find chunks that are semantically relevant to a query even when they use different vocabulary — for example, matching "car engine failure" to a chunk about "vehicle motor breakdown". The choice of model matters: a larger model produces richer vectors but is slower and uses more memory. `all-MiniLM-L6-v2` is a popular balance between quality and speed. Using a `Protocol` rather than a hard dependency means you can swap in a different embedding model (e.g. an API-based one) without changing the rest of the pipeline.

## How it connects
- Upstream: [[Chunking]]
- Downstream: [[Vector Store (ANN)]]
- Related: [[Hybrid Search]]

## In this codebase
- [rag/embedder.py](../../rag/embedder.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
