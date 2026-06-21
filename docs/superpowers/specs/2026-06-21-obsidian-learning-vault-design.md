# Obsidian Learning Vault — Design

**Date:** 2026-06-21
**Status:** Approved (design phase)

## Purpose

Create an Obsidian vault that visualizes how RAG concepts (chunking, embeddings,
indexing, retrieval, fusion, generation, …) relate to each other and to the code
that implements them. The vault is the **reference layer** of the learning workflow;
**Anki** remains the **active-recall layer**.

Division of labor:
- **Vault (Claude-authored):** clear, well-structured concept explanations + the
  concept graph + links to code and Anki questions.
- **Anki (user-authored answers):** retention via question-side cards the user
  answers themselves. See `anki-card-workflow` memory.
- **`learning-progress` memory:** single source of truth for mastery status —
  deliberately NOT duplicated into the vault.

## Approach

**Pipeline-stage concept notes.** One note per RAG pipeline stage, each mapping
~1:1 to a code module. The wikilinks between notes follow the data flow, so
Obsidian's graph view renders the pipeline as it actually runs. Chosen over
coarse topic-cluster notes (too little granularity) and atomic Zettelkasten
(too much upkeep for a starting vault).

## Structure

```
docs/vault/
  _templates/
    concept.md              # template for creating new concept notes
  Concepts/
    Loading.md
    Chunking.md
    Embeddings.md
    Vector Store (ANN).md
    Keyword Index (BM25).md
    Retrieval.md
    Fusion (RRF).md
    Generation.md
    Citations.md
    Hybrid Search.md        # cross-cutting concept (BM25 + vectors + RRF)
  RAG Pipeline.md           # Map-of-Content: the flow as an ordered index
  README.md                 # how to open and use the vault
```

Vault root is `docs/vault/`. Obsidian opens this folder. The vault is committed
with the code so concept notes are version-controlled alongside what they describe.

## Concept note format

Front matter + fixed sections. Claude writes the explanation sections; the Anki
section mirrors the question-side prompts for that concept.

```markdown
---
tags: [concept, phase-1]
code: rag/chunker.py
anki: "RAG Bootcamp::Phase 1"
---

# Chunking

## What it is
<Claude-authored: clear, simple explanation>

## Why / when it matters
<Claude-authored: motivation and tradeoffs>

## How it connects
- Upstream: [[Loading]]
- Downstream: [[Embeddings]]
- Related: [[Hybrid Search]]

## In this codebase
- [rag/chunker.py](../../rag/chunker.py)

## Anki questions
- (question-side prompts mirrored from the deck, or placeholder until pushed)
```

### Conventions

- **Concept ↔ concept links:** Obsidian wikilinks (`[[Embeddings]]`). These power
  the graph view — the core deliverable.
- **Concept ↔ code links:** relative markdown links (`../../rag/chunker.py`) so they
  resolve and open from inside Obsidian without turning the whole repo into a vault.
- **Mastery status:** NOT stored in notes. Lives only in `learning-progress` memory.
- **Explanations:** Claude-authored for ALL RAG pipeline concepts now, including ones
  not yet formally covered in tutoring — the vault is a complete read-ahead reference.

## Concept → code mapping

| Note                     | Code module            | Pipeline role                          |
|--------------------------|------------------------|----------------------------------------|
| Loading                  | `rag/loader.py`        | read source documents                  |
| Chunking                 | `rag/chunker.py`       | split documents into passages          |
| Embeddings               | `rag/embedder.py`      | passages → dense vectors               |
| Vector Store (ANN)       | `rag/vector_store.py`  | index + nearest-neighbor dense search  |
| Keyword Index (BM25)     | `rag/keyword_index.py` | sparse lexical search                  |
| Retrieval                | `rag/retriever.py`     | orchestrate dense + sparse retrieval   |
| Fusion (RRF)             | `rag/fusion.py`        | combine ranked lists                   |
| Generation               | `rag/generator.py`     | LLM answer from retrieved context      |
| Citations                | `rag/citations.py`     | attribute answer spans to sources      |
| Hybrid Search            | (cross-cutting)        | why dense + sparse + RRF together      |

`RAG Pipeline.md` (Map-of-Content) lists these in flow order with wikilinks, giving
a hand-curated overview alongside Obsidian's auto-generated graph.

## Scope

**In scope (this build):** the 9 pipeline concept notes + Hybrid Search, the
`RAG Pipeline` MOC, the `concept.md` template, and the vault `README.md`.

**Out of scope (later, via template):** Kubernetes, async/FastAPI, and other later
roadmap phases. Added when the user reaches them, so the graph stays honest about
current progress.

## Success criteria

1. Opening `docs/vault/` in Obsidian shows a connected graph of RAG concepts.
2. Each concept note has a Claude-written explanation, a working relative link to
   its code module, concept-to-concept wikilinks, and an Anki section.
3. Creating a new concept note from `_templates/concept.md` is trivial.
4. No mastery status duplicated from `learning-progress`.
