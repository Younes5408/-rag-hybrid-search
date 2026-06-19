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
python -m rag.ingest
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
