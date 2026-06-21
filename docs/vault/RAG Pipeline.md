# RAG Pipeline

This is the entry point to the RAG pipeline learning vault. Open the graph view to see how concepts connect, then follow the data flow below to understand how each stage transforms information from raw documents to final answers.

## Pipeline (in flow order)

1. [[Loading]] — Ingest raw documents from various sources
2. [[Chunking]] — Split documents into manageable pieces
3. [[Embeddings]] — Convert text chunks into dense vector representations
4. [[Vector Store (ANN)]] / [[Keyword Index (BM25)]] — Index chunks for retrieval (dense and sparse search in parallel)
5. [[Retrieval]] — Fetch relevant chunks using vector and keyword indices
6. [[Fusion (RRF)]] — Combine and rank results from multiple retrieval methods
7. [[Generation]] — Use retrieved context to generate an answer with an LLM
8. [[Citations]] — Link generated answers back to source documents

## Cross-cutting

[[Hybrid Search]] — A unified retrieval strategy combining dense vector search with sparse keyword matching to improve recall and relevance.

> **Current pipeline status:** Steps 4b ([[Keyword Index (BM25)]]) and 6 ([[Fusion (RRF)]]) are implemented and tested but not yet active in the wired pipeline. The live query flow (`rag/pipeline.py` + `rag/api.py`) currently runs dense-only (steps 3 → 4a → 5 → 7 → 8); hybrid fusion is the next integration step.
