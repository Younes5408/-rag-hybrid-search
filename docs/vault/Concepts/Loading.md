---
tags: [concept, phase-1]
code: rag/loader.py
anki: "RAG Bootcamp::Phase 1"
---

# Loading

## What it is
Loading is the first stage of the RAG pipeline: reading raw documents from disk and turning them into a structured form the rest of the pipeline can work with. In this codebase, `load_documents(directory)` scans a folder for `.md` files, reads each one as UTF-8 text, and returns a list of `LoadedDoc` dataclasses — each holding the full `text`, the filename as `source`, and a `title` extracted from the first `# ` heading (falling back to the filename if none is found). Files that can't be read (permission errors, encoding issues) are silently skipped so one bad file doesn't crash the whole batch.

## Why / when it matters
Every RAG system needs a reliable way to ingest its knowledge base before any retrieval can happen. By normalising documents into a common `LoadedDoc` shape right at the boundary, all downstream stages (chunker, embedder, keyword index) can work with a clean, consistent interface and never touch the filesystem directly. The title extraction matters later for citations: it gives the LLM a human-readable label to attach to each source. Skipping unreadable files is a pragmatic choice that keeps batch ingestion robust, but it means failures are silent — in production you'd want to log them.

## How it connects
- Downstream: [[Chunking]]

## In this codebase
- [rag/loader.py](../../rag/loader.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
