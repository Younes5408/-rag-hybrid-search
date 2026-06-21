# Obsidian Learning Vault Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an Obsidian vault under `docs/vault/` that visualizes how RAG concepts relate to each other and to the `rag/` code.

**Architecture:** Pipeline-stage concept notes (one per `rag/` module) linked by Obsidian wikilinks for the graph view, plus a Map-of-Content index, a note template, and a README. Claude authors explanations; mastery stays in the `learning-progress` memory; Anki stays the recall layer.

**Tech Stack:** Plain Markdown + Obsidian (wikilinks for concept↔concept, relative markdown links for concept↔code). No plugins, no build tooling.

## Global Constraints

- Vault root: `docs/vault/`. Obsidian opens this folder.
- Concept↔concept links: Obsidian wikilinks `[[Note Name]]` (must match a note filename without `.md`).
- Concept↔code links: relative markdown links `[rag/x.py](../../rag/x.py)` (relative to `docs/vault/Concepts/`).
- NO mastery status in any note — that lives only in `learning-progress` memory.
- Explanations Claude-authored for ALL RAG concepts now (including not-yet-taught ones).
- Out of scope: Kubernetes, async/FastAPI, later phases.
- Spec: `docs/superpowers/specs/2026-06-21-obsidian-learning-vault-design.md`.

---

### Task 1: Vault scaffold — template + README

**Files:**
- Create: `docs/vault/_templates/concept.md`
- Create: `docs/vault/README.md`

**Interfaces:**
- Produces: the canonical concept-note structure (front matter + fixed sections) every later task copies; the wikilink/code-link conventions.

- [ ] **Step 1: Create the concept template**

`docs/vault/_templates/concept.md`:

```markdown
---
tags: [concept, phase-1]
code:
anki:
---

# <Concept Name>

## What it is
<clear, simple explanation>

## Why / when it matters
<motivation and tradeoffs>

## How it connects
- Upstream: [[ ]]
- Downstream: [[ ]]
- Related: [[ ]]

## In this codebase
- [rag/<file>.py](../../rag/<file>.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
```

- [ ] **Step 2: Create the vault README**

`docs/vault/README.md`: explain (1) open this folder as an Obsidian vault, (2) the graph view shows the RAG pipeline, (3) concept notes live in `Concepts/`, `RAG Pipeline.md` is the curated index, (4) new concepts: copy `_templates/concept.md`, (5) explanations are Claude-authored, mastery is tracked elsewhere, Anki holds recall.

- [ ] **Step 3: Verify structure**

Run: `ls docs/vault docs/vault/_templates`
Expected: `concept.md`, `README.md` present.

- [ ] **Step 4: Commit**

```bash
git add docs/vault/_templates/concept.md docs/vault/README.md
git commit -m "feat: scaffold Obsidian vault template and README"
```

---

### Task 2: Pipeline concept notes (loader → generator + citations)

**Files (all Create):**
- `docs/vault/Concepts/Loading.md`
- `docs/vault/Concepts/Chunking.md`
- `docs/vault/Concepts/Embeddings.md`
- `docs/vault/Concepts/Vector Store (ANN).md`
- `docs/vault/Concepts/Keyword Index (BM25).md`
- `docs/vault/Concepts/Retrieval.md`
- `docs/vault/Concepts/Fusion (RRF).md`
- `docs/vault/Concepts/Generation.md`
- `docs/vault/Concepts/Citations.md`

**Interfaces:**
- Consumes: the template structure from Task 1.
- Produces: 9 concept notes whose wikilinks form the pipeline graph. Filenames are the wikilink targets used by Task 3 and Task 4.

**Authoring rules for each note:**
- Fill `What it is` and `Why / when it matters` with a clear, accurate explanation (read the matching `rag/` module first to ground it in the actual implementation).
- `code:` front matter = the module path; `In this codebase` = relative link to it.
- `How it connects` wikilinks follow the flow order below. Every wikilink target MUST be an actual note filename created in this build.
- Leave `Anki questions` as the placeholder line unless a covered prompt already exists.

**Flow order and links (Upstream → Downstream):**

| Note | code | Upstream | Downstream | Related |
|---|---|---|---|---|
| Loading | rag/loader.py | — | [[Chunking]] | — |
| Chunking | rag/chunker.py | [[Loading]] | [[Embeddings]] | [[Keyword Index (BM25)]] |
| Embeddings | rag/embedder.py | [[Chunking]] | [[Vector Store (ANN)]] | [[Hybrid Search]] |
| Vector Store (ANN) | rag/vector_store.py | [[Embeddings]] | [[Retrieval]] | [[Hybrid Search]] |
| Keyword Index (BM25) | rag/keyword_index.py | [[Chunking]] | [[Retrieval]] | [[Hybrid Search]] |
| Retrieval | rag/retriever.py | [[Vector Store (ANN)]], [[Keyword Index (BM25)]] | [[Fusion (RRF)]] | [[Hybrid Search]] |
| Fusion (RRF) | rag/fusion.py | [[Retrieval]] | [[Generation]] | [[Hybrid Search]] |
| Generation | rag/generator.py | [[Fusion (RRF)]] | [[Citations]] | — |
| Citations | rag/citations.py | [[Generation]] | — | — |

- [ ] **Step 1: Read the source modules**

Run: read `rag/loader.py`, `rag/chunker.py`, `rag/embedder.py`, `rag/vector_store.py`, `rag/keyword_index.py`, `rag/retriever.py`, `rag/fusion.py`, `rag/generator.py`, `rag/citations.py` so explanations match the real code.

- [ ] **Step 2: Write the 9 notes** using the template, the table above, and the source reading. One file per note.

- [ ] **Step 3: Verify code links resolve**

Run: `for f in loader chunker embedder vector_store keyword_index retriever fusion generator citations; do test -f "rag/$f.py" && echo "ok $f" || echo "MISSING $f"; done`
Expected: `ok` for all 9.

- [ ] **Step 4: Commit**

```bash
git add "docs/vault/Concepts/"
git commit -m "feat: add RAG pipeline concept notes"
```

---

### Task 3: Cross-cutting note — Hybrid Search

**Files:**
- Create: `docs/vault/Concepts/Hybrid Search.md`

**Interfaces:**
- Consumes: pipeline notes from Task 2 (it links to them).
- Produces: `[[Hybrid Search]]` target referenced by several Task 2 notes.

- [ ] **Step 1: Write the note**

Explain why dense (vector) + sparse (BM25) retrieval combined via RRF beats either alone — ground it in the `learning-progress` insight that embeddings blur rare exact tokens (e.g. "SEV1") which BM25 recovers. `How it connects` links: `[[Embeddings]]`, `[[Vector Store (ANN)]]`, `[[Keyword Index (BM25)]]`, `[[Retrieval]]`, `[[Fusion (RRF)]]`. No single `code:` module (cross-cutting); reference `rag/retriever.py` and `rag/fusion.py` in `In this codebase`.

- [ ] **Step 2: Verify back-links are reciprocal**

Run: `grep -rl "Hybrid Search" docs/vault/Concepts/`
Expected: the notes that list it as Related (Embeddings, Vector Store, Keyword Index, Retrieval, Fusion) plus the note itself.

- [ ] **Step 3: Commit**

```bash
git add "docs/vault/Concepts/Hybrid Search.md"
git commit -m "feat: add Hybrid Search cross-cutting concept note"
```

---

### Task 4: Map-of-Content index

**Files:**
- Create: `docs/vault/RAG Pipeline.md`

**Interfaces:**
- Consumes: all concept note filenames from Tasks 2–3.
- Produces: the curated entry point to the vault.

- [ ] **Step 1: Write the MOC**

`docs/vault/RAG Pipeline.md`: a short intro, then the pipeline in flow order as an ordered list of wikilinks (`[[Loading]] → [[Chunking]] → [[Embeddings]] → [[Vector Store (ANN)]] / [[Keyword Index (BM25)]] → [[Retrieval]] → [[Fusion (RRF)]] → [[Generation]] → [[Citations]]`), plus a "Cross-cutting" section linking `[[Hybrid Search]]`.

- [ ] **Step 2: Verify every wikilink target exists**

Run: `grep -oE "\[\[[^]]+\]\]" "docs/vault/RAG Pipeline.md" | sed -E 's/\[\[|\]\]//g' | while read n; do test -f "docs/vault/Concepts/$n.md" && echo "ok $n" || echo "MISSING $n"; done`
Expected: `ok` for every link.

- [ ] **Step 3: Commit**

```bash
git add "docs/vault/RAG Pipeline.md"
git commit -m "feat: add RAG Pipeline map-of-content index"
```

---

### Task 5: Whole-vault link integrity check

**Files:** none (verification only).

- [ ] **Step 1: Every wikilink across the vault resolves to a note**

Run:
```bash
grep -rhoE "\[\[[^]]+\]\]" docs/vault | sed -E 's/\[\[|\]\]//g' | sort -u | while read n; do \
  test -f "docs/vault/Concepts/$n.md" -o -f "docs/vault/$n.md" && echo "ok $n" || echo "BROKEN $n"; done
```
Expected: no `BROKEN` lines.

- [ ] **Step 2: Every relative code link points to a real file**

Run:
```bash
grep -rhoE "\.\./\.\./rag/[a-z_]+\.py" docs/vault | sort -u | while read p; do \
  test -f "${p#../../}" && echo "ok $p" || echo "BROKEN $p"; done
```
Expected: no `BROKEN` lines.

- [ ] **Step 3 (manual): Open in Obsidian** — confirm the graph view renders the pipeline and no broken-link nodes appear. If clean, the build is done.

---

## Self-Review

**Spec coverage:**
- Vault root `docs/vault/`, committed with code — Task 1. ✓
- 9 pipeline notes + Hybrid Search (10 notes) — Tasks 2–3. ✓
- Concept note format (front matter + sections) — Task 1 template, applied 2–3. ✓
- Wikilinks for graph; relative code links — Tasks 2–4, verified Task 5. ✓
- No mastery status in notes — Global Constraints + template (none present). ✓
- Claude-authored explanations for all RAG concepts incl. uncovered — Task 2 rules. ✓
- RAG Pipeline MOC — Task 4. ✓
- Template + README — Task 1. ✓
- Kubernetes/later phases out of scope — Global Constraints. ✓

**Placeholder scan:** The `Anki questions` placeholder line is intentional (per spec). No "TBD/TODO" in deliverables.

**Type/name consistency:** Wikilink targets in the Task 2 table, Task 3, and Task 4 all match the exact filenames in the Files lists (e.g. `Vector Store (ANN)`, `Fusion (RRF)`, `Keyword Index (BM25)` used consistently). ✓
