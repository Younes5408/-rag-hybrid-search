---
tags: [concept, phase-1]
code: rag/citations.py
anki: "RAG Bootcamp::Phase 1"
---

# Citations

## What it is
Citations is the final stage of the pipeline: after the LLM produces its answer, this step parses the bracketed markers (like `[1]`, `[2]`) from the answer text and resolves them back to actual source filenames. The function `extract_cited_sources(answer, context)` uses a regex `\[(\d+)\]` to find all citation markers in the answer, looks up the corresponding `RetrievedChunk` from the context list by 1-based index, and returns a deduplicated list of source filenames in the order they were first cited. References to out-of-range indices are silently ignored.

## Why / when it matters
Showing users which documents an answer came from is critical for trust and verifiability — especially in enterprise RAG systems where the knowledge base is a company's internal documentation. Without citations, the user has to take the LLM's answer on faith. With citations, they can click through to the original source and check. This design works because the generator was instructed to use `[1]`, `[2]` markers that correspond to the numbered sources in the prompt — so parsing those markers is a reliable mapping back to the `context` list. The deduplication ensures each source appears at most once in the citation list even if the model cited it multiple times.

## How it connects
- Upstream: [[Generation]]

## In this codebase
- [rag/citations.py](../../rag/citations.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
