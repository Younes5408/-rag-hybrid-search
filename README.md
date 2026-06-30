# RAG Hybrid Search Over Internal Docs

A learning-first, production-style Retrieval-Augmented Generation system. Phase 1
delivers a working vertical slice: ingest markdown docs, embed locally, store in
ChromaDB, retrieve top-k chunks, and generate a grounded, cited answer via Groq.

## Setup

```bash
python -m venv .venv
source .venv/Scripts/activate   # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env            # then put your free Groq key in .env
```

## Ingest the docs

```bash
python -m rag.ingest      # idempotent: re-running upserts, never duplicates
```

## Compare retrieval modes (Phase 2)

Hybrid search combines dense vector search with BM25 keyword search, fused via
Reciprocal Rank Fusion. To see dense vs sparse vs hybrid side by side:

```bash
python -m rag.ingest      # if not already done
python -m rag.compare
```

The `/query` endpoint uses hybrid retrieval by default.

## Evaluate retrieval quality (Phase 3)

Measure recall@k and MRR over a labeled question set (`eval/questions.json`),
comparing dense vs sparse vs hybrid:

```bash
python -m rag.ingest        # if not already done
python -m rag.evaluation    # free; no LLM calls
```

To also score answer quality (citation correctness + refusal) against Groq:

```bash
RUN_GROQ_LIVE=1 python -m rag.evaluation
```

## Run the API

```bash
uvicorn rag.api:app --reload
# then in another shell:
curl -X POST localhost:8000/query -H "content-type: application/json" \
  -d '{"question":"How many PTO days do employees get?"}'
```

## Tests

```bash
pytest                 # full offline suite (no API calls)
RUN_GROQ_LIVE=1 pytest -m live   # the single real-Groq integration test
```
