---
tags: [concept, phase-1]
code: rag/chunker.py
anki: "RAG Bootcamp::Phase 1"
---

# Chunking

## What it is
Chunking splits a long document into smaller, overlapping windows of text so they can be embedded and retrieved individually. The `Chunker` class takes two parameters: `chunk_size` (maximum characters per chunk) and `overlap` (how many characters the next chunk shares with the previous one). It slides a window across the text with a step of `chunk_size - overlap`, producing `Chunk` objects that carry the text window, the source filename, the document title, and a zero-based `chunk_index`. Each chunk gets a unique id in the form `"filename::index"` so it can be tracked through the rest of the pipeline.

## Why / when it matters
LLM context windows and embedding models both have token limits, so you can't feed an entire document as one unit. One important detail: in this implementation `chunk_size` and `overlap` are measured in **characters**, not tokens. Production systems often chunk by tokens to align precisely with model limits, so be aware the motivation (token limits) and the unit of measurement (characters) differ here. Smaller chunks also give more precise retrieval: you surface the specific paragraph that answers the question rather than a whole article. The overlap is critical — without it, a sentence split exactly at a chunk boundary would be lost from both neighbours. The tradeoff is size vs. precision: large chunks preserve more context but reduce retrieval specificity; small chunks are more targeted but may lose the surrounding context the LLM needs to give a good answer.

## How it connects
- Upstream: [[Loading]]
- Downstream: [[Embeddings]]
- Related: [[Keyword Index (BM25)]]

## In this codebase
- [rag/chunker.py](../../rag/chunker.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
