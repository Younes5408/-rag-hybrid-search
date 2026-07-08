# RAG Phase 6b — Qdrant Swap (Design)

**Status:** approved (brainstorm complete, 2026-07-09).

**Goal:** Replace the embedded-Chroma + per-process in-memory BM25 retrieval with **Qdrant**
as a config-selectable backend: one collection carrying a **named dense vector** and a
**named sparse vector**, with **RRF fused server-side** via Qdrant's Query API. A new
`QdrantHybridRetriever` sits behind the existing `SearchRetriever` seam so `QueryService`
and the API are untouched. The api pod becomes **stateless** (no local index), which closes
PRODUCTION.md gaps #1 (single-writer Chroma file) and #2 (in-memory BM25) and makes
**`replicas>1`** legal — demonstrated with `replicas: 2` in k8s. Eval is re-run to prove
retrieval parity against the current numbers.

**Why:** Phase 6 decomposition (locked in 6a): 6a stack-on-k8s → **6b Qdrant swap** →
6c Prometheus+Grafana. 6b is where the retrieval engine moves from embedded/in-process to a
real vector database with server-side sparse + fusion — the production upgrade the seams
(`VectorStore`, `SearchRetriever`) were built for since Phase 2. Learning payoff: named
vectors, sparse vectors + IDF modifier, server-side RRF, StatefulSet + PVC for a stateful DB,
and the horizontal-scale unlock.

## Decisions (locked during brainstorming)

1. **Sparse strategy: Option A — own tokenizer + Qdrant `modifier=Idf`.** Reuse the existing
   stemmed `tokenize()` to build sparse vectors `{term_id: term_frequency}`; Qdrant computes
   IDF collection-wide at query time. Score is `Σ idf(t)·tf` (TF·IDF), **not full BM25** — it
   drops BM25's tf-saturation (k1) and length-normalization (b). Keeps stemming (the eval win),
   adds no heavy dependency, and — crucially — makes IDF a server-side/collection property so
   the pod holds no state. **Documented fallback: Option C** (bake full BM25 tf-saturation +
   length-norm, using ingest-time avg doc length, into the sparse *values*, IDF still via the
   modifier) — escalate **only if** the eval re-run shows hybrid regressing.
2. **Backend is config-selectable, not a hard rip-out.** `RETRIEVAL_BACKEND` (`chroma` default
   | `qdrant`) + `QDRANT_URL`. Chroma + in-memory BM25 stays the zero-infra local/default path
   (keeps all 64 tests green, keeps the swap reversible and A/B-comparable). **Qdrant is the new
   backend for compose + k8s.** In-memory BM25 (`KeywordIndex`) is retired **on the Qdrant path**
   (unused), not deleted.
3. **One collection, two named vectors.** Collection `docs`: named vector `dense` (384-d,
   cosine) + named sparse vector `sparse` (`modifier=Idf`). A single Query API call prefetches
   both branches and fuses with `FusionQuery(RRF)` server-side. RRF replaces the client-side
   fusion in `HybridRetriever`.
4. **Term-id mapping: stateless 32-bit hash of the stemmed term.** No persisted vocabulary →
   ingest stays stateless and idempotent. Collisions are negligible at this corpus scale and,
   if they occur, degrade ranking marginally rather than corrupting data.
5. **Testing: qdrant-client local in-process mode (`QdrantClient(":memory:")`).** Real sparse +
   Query API fusion semantics, hermetic, fast, no container, no network gating. **Fallback** if
   local mode lacks Query-API fusion: gate those integration tests behind a running Qdrant with a
   `qdrant` pytest marker (mirrors the existing `live` Groq marker) — unit tests for `to_sparse`
   and config stay hermetic regardless.

## Architecture

```
Query path (Qdrant backend):

  question ─▶ Embedder.embed         ─▶ dense query vector (384-d)
          └▶ sparse.to_sparse        ─▶ sparse query vector {term_id: tf}
                        │
                        ▼
        QdrantHybridRetriever.retrieve(query)
                        │  one Query API call:
                        │   prefetch[ dense (using="dense", limit=candidate_k),
                        │             sparse (using="sparse", limit=candidate_k) ]
                        │   query = FusionQuery(fusion=RRF), limit=top_k
                        ▼
             Qdrant collection "docs"  (server-side IDF + server-side RRF)
                        ▼
             list[RetrievedChunk]  ─▶ (unchanged) Generator → citations → Answer

Ingest path:

  docs ─▶ chunk ─▶ Embedder.embed (dense) + sparse.to_sparse (sparse)
       ─▶ QdrantVectorStore.add(chunks, dense_embeddings)  # computes sparse internally
       ─▶ upsert points {id, vectors:{dense, sparse}, payload:{source,title,chunk_index,text}}
```

## Components (new / changed)

| File | Change | Key points |
|---|---|---|
| `rag/sparse.py` | **NEW** | `to_sparse(text) -> dict[int, float]`: reuse `keyword_index.tokenize()` (stemming preserved) → term-frequency map keyed by 32-bit hash of each stemmed term. Pure function, fully unit-tested, no Qdrant import. |
| `rag/vector_store.py` | **MODIFY** | Add `QdrantVectorStore`. Satisfies the `VectorStore` Protocol (`add`, `query`, `all_chunks`) for the dense path, plus `query_sparse(sparse_vec, k)` and `query_hybrid(dense_vec, sparse_vec, k)`. `__init__` creates the collection with both named vectors if absent (dense: size 384 / cosine; sparse: `modifier=Idf`). `add()` computes each chunk's sparse vector via `rag/sparse.py` and **upserts** (idempotent). `all_chunks()` scrolls the collection. `InMemoryVectorStore`/`ChromaVectorStore` unchanged. |
| `rag/retriever.py` | **MODIFY** | Add `QdrantHybridRetriever(embedder, store, top_k, candidate_k)` implementing `SearchRetriever.retrieve`: embed + `to_sparse` the query, call `store.query_hybrid`. Existing `Retriever`/`HybridRetriever` unchanged. |
| `rag/config.py` | **MODIFY** | Add `retrieval_backend` (`RETRIEVAL_BACKEND`, default `chroma`) and `qdrant_url` (`QDRANT_URL`, default `http://localhost:6333`). |
| `rag/api.py` | **MODIFY** | `get_query_service()` branches on backend: `qdrant` → `QdrantVectorStore` + `QdrantHybridRetriever` (no `KeywordIndex` built); `chroma` → existing path. |
| `rag/ingest.py` | **MODIFY** | `main()` selects store by backend (`QdrantVectorStore` for qdrant). `ingest_documents()` signature unchanged (still takes a `VectorStore`). |
| `rag/compare.py` | **MODIFY** | On the qdrant backend, `dense`/`sparse`/`hybrid` columns come from `query`/`query_sparse`/`query_hybrid` on the store; chroma path unchanged. |
| `rag/evaluation.py` | **MODIFY** | Build the retriever per backend so the scorecard runs against Qdrant for the parity check. |
| `requirements.txt` | **MODIFY** | Add `qdrant-client` (pinned, e.g. `qdrant-client==1.*`, exact minor confirmed by the spike). Keep `rank-bm25`/`snowballstemmer` (chroma path + shared tokenizer still use them). |

**Interfaces preserved:** `SearchRetriever.retrieve(query) -> list[RetrievedChunk]` and
`VectorStore.{add,query,all_chunks}` are unchanged, so `QueryService`, the FastAPI layer, the
generator, and citations need no edits beyond composition-root wiring.

## Data flow (deployment, runtime)

1. Qdrant runs as its own service/pod with a PVC.
2. `ingest` connects to `QDRANT_URL`, creates the `docs` collection (both named vectors) if
   absent, upserts all chunks (dense + sparse), exits.
3. `api` (now stateless) connects to `QDRANT_URL`, serves `/query` by issuing the two-prefetch
   RRF Query API call. No local Chroma file, no in-memory BM25 → any replica can serve any request.
4. Query flows Ingress → api replica → Qdrant (server-side IDF + RRF) → Groq → cited answer.

## Deployment

**k8s (`k8s/`):**
- `k8s/07-qdrant.yaml` — **StatefulSet** `qdrant` (image `qdrant/qdrant`), headless **Service**
  `qdrant`, `volumeClaimTemplates` PVC for `/qdrant/storage`. Readiness/liveness on Qdrant's
  health endpoint.
- `k8s/01-config.yaml` — add `RETRIEVAL_BACKEND=qdrant`, `QDRANT_URL=http://qdrant:6333`.
- `k8s/03-ingest-job.yaml` — drop the chroma-data mount; keep the model-cache PVC (embedding
  model still needed to build dense vectors); depends on Qdrant reachable (initContainer waits
  for the qdrant Service).
- `k8s/04-api.yaml` — **`replicas: 2`**; drop the chroma-data volume + the Chroma index
  initContainer; add an initContainer that waits until the `docs` collection is populated in
  Qdrant (or gate readiness on it). Keeps readiness/liveness probes.
- `chroma-data` PVC removed from the api/ingest path (Qdrant PVC replaces it).

**compose (`compose.yaml`):**
- Add a `qdrant` service + named volume; `qdrant` healthcheck; `ingest` and `api` set
  `RETRIEVAL_BACKEND=qdrant` + `QDRANT_URL=http://qdrant:6333` and depend on qdrant healthy.

## Error handling / edge cases

- **`qdrant-client` incompatible with Python 3.14** (like chromadb 0.5): **first implementation
  step is a compatibility spike** (import + spin up `:memory:` + a round-trip). If it fails,
  fall back to Qdrant's HTTP REST API via the already-present `httpx` instead of the SDK; the
  spec's interfaces are unchanged either way. This risk gates the whole phase, so it goes first.
- **Empty collection at api start:** api initContainer / readiness waits until `docs` has points
  (mirrors 6a's index-gate), so a replica never serves before ingest completes.
- **Hash collision in sparse ids:** two distinct stemmed terms share an id → their tf's merge;
  marginal ranking effect, no crash. Accepted at this scale; noted in code.
- **Eval regression:** if hybrid recall@k / MRR drops below the current baseline (R@1 1.0,
  MRR 1.0, R@3 1.0), escalate sparse from Option A → Option C and re-run before shipping.
- **Placeholder GROQ key:** unchanged accepted state — `/health` green, `/query` 500 at Groq.

## Verification

1. **Compatibility spike passes** (qdrant-client on 3.14, or REST fallback chosen).
2. **Unit tests:** `to_sparse` (tokenization, hashing, tf counts), config backend selection.
3. **Integration tests** (`:memory:` or gated real Qdrant): ingest → dense-only, sparse-only,
   and hybrid queries return expected chunks; upsert idempotency; `all_chunks()` round-trip.
4. **Full suite green:** existing 64 + new tests; chroma path untouched.
5. **Eval parity:** `python -m rag.evaluation` on the Qdrant backend — recall@k / MRR meet or
   beat the current baseline (else escalate to Option C).
6. **compose:** `docker compose up --build` → `qdrant` healthy, ingest completes, `/api/query`
   returns a cited answer through nginx.
7. **k8s:** apply → `qdrant` StatefulSet Running + PVC bound, ingest `Completed`, **api `2/2`
   Ready**, e2e cited answer at `http://localhost/`. **Scale demo:** both api replicas serve
   (no per-pod state).

## Out of scope (→ later)

- Prometheus/Grafana, Qdrant metrics scraping → **6c**.
- HPA/autoscaling, Qdrant clustering/replication, quantization, TLS/auth to Qdrant, registry →
  later/stretch.
- Deleting Chroma/BM25 entirely — deliberately retained as the local default and A/B baseline.

## Deliverables

| Path | Change |
|---|---|
| `rag/sparse.py` | NEW — `to_sparse` (own-tokenizer sparse vectors) |
| `rag/vector_store.py` | MODIFY — `QdrantVectorStore` (dense + sparse + hybrid, idempotent upsert) |
| `rag/retriever.py` | MODIFY — `QdrantHybridRetriever` behind `SearchRetriever` |
| `rag/config.py` | MODIFY — `RETRIEVAL_BACKEND`, `QDRANT_URL` |
| `rag/api.py`, `rag/ingest.py`, `rag/compare.py`, `rag/evaluation.py` | MODIFY — backend-selecting composition roots |
| `tests/…` | NEW — unit (`to_sparse`, config) + integration (Qdrant `:memory:`/gated) |
| `requirements.txt` | MODIFY — add `qdrant-client` |
| `compose.yaml` | MODIFY — `qdrant` service + volume; api/ingest point at it |
| `k8s/07-qdrant.yaml` | NEW — Qdrant StatefulSet + headless Service + PVC |
| `k8s/01-config.yaml`, `k8s/03-ingest-job.yaml`, `k8s/04-api.yaml` | MODIFY — backend env, drop Chroma mount, api `replicas: 2`, Qdrant readiness gate |
| `README.md`, `docs/PRODUCTION.md` | MODIFY — Qdrant run steps; gaps #1/#2 → 🟢, replicas>1 unlocked |
| `docs/learning/rag-tutor-brief.md`, memory | UPDATE at phase end |
