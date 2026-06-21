---
tags: [concept, phase-1]
code: rag/vector_store.py
anki: "RAG Bootcamp::Phase 1"
---

# Vector Store (ANN)

## What it is
A vector store is a data structure that holds chunk embeddings and can quickly find the most similar ones to a query embedding. "ANN" stands for Approximate Nearest Neighbour — a family of algorithms that trade a small accuracy loss for much faster search than comparing every stored vector exactly. This codebase defines a `VectorStore` protocol with two methods: `add(chunks, embeddings)` to ingest data, and `query(embedding, k)` to retrieve the top-k most similar chunks. There are two implementations: `InMemoryVectorStore` computes exact cosine similarity with a brute-force loop (fine for small datasets), and `ChromaVectorStore` delegates to ChromaDB, which uses HNSW (Hierarchical Navigable Small World graphs) for scalable ANN search. Both return `RetrievedChunk` objects that pair a `Chunk` with its similarity `score`. One gotcha: Chroma returns a cosine **distance** (lower = more similar), so `ChromaVectorStore` converts it with `score = 1.0 - distance` before returning, making the scores directly comparable to the cosine similarity values produced by `InMemoryVectorStore`.

## Why / when it matters
Semantic search would be impossibly slow without a vector store: brute-force comparison grows linearly with the number of chunks. ANN indexes like HNSW can search millions of vectors in milliseconds. The `InMemoryVectorStore` is useful for development and testing because it has zero external dependencies and produces exact results. `ChromaVectorStore` is the production choice — it persists to disk and scales to large corpora. The `VectorStore` protocol means you can switch between them without touching any other code, which is a key design principle in this project.

## How it connects
- Upstream: [[Embeddings]]
- Downstream: [[Retrieval]]
- Related: [[Hybrid Search]]

## In this codebase
- [rag/vector_store.py](../../rag/vector_store.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
