# Production & Scaling Considerations

This is a **learning-first** project, built as a correct, well-tested, well-seamed
system — not a hardened production service. This document is honest about the gaps,
why each is acceptable *now*, and where it gets addressed. Most fixes are
**implementation swaps behind existing interfaces**, not rewrites — that is the whole
point of the `Embedder` / `VectorStore` / `Generator` / `SearchRetriever` seams.

Legend: 🟢 done · 🟡 partially mitigated · 🔴 known gap (with a plan).

---

## 1. Sparse (BM25) index is in-memory and per-process — 🔴 → Phase 6

**Now:** `KeywordIndex` loads every chunk into RAM and tokenizes it at startup
(`KeywordIndex(store.all_chunks())`).

**Why it doesn't scale:**
- With N API replicas in Kubernetes you get N full copies in memory; they can drift if
  the corpus changes.
- Doesn't fit when corpus > RAM; startup gets slow (rebuild on every boot).
- Static: re-ingested docs aren't visible to running pods until restart.

**Mitigation (Phase 6):** move sparse search server-side. **Qdrant** supports sparse
vectors / native hybrid, so the in-memory `KeywordIndex` is replaced by a server query.
Because retrieval sits behind the **`SearchRetriever`** seam, a `QdrantHybridRetriever`
drops into `QueryService`/the API with **zero changes** to either.

**Acceptable now:** the synthetic corpus is 10 chunks. In-memory BM25 is the right
simple choice for learning the algorithm.

## 2. ChromaDB file-mode is single-node — 🔴 → Phase 6

**Now:** `ChromaVectorStore` uses a local `PersistentClient` (embedded DB on local disk).

**Why it doesn't scale:** an embedded DB cannot be safely shared by multiple pods; no
replication or backup. Multi-replica serving is impossible in this mode.

**Mitigation (Phase 6):** swap to **Qdrant** as a networked server (its own Deployment +
PersistentVolumeClaim). This is an implementation of the existing `VectorStore` Protocol.

## 3. Embeddings run in-process on CPU — 🟡 → later (behind `Embedder` seam)

**Now:** `SentenceTransformerEmbedder` loads the model into each process and runs CPU
inference.

**Why it matters at scale:** model memory multiplies per replica; CPU embedding is a
latency bottleneck under load; **re-ingestion embedding the whole corpus should not run
inside the API process.**

**Mitigation:** query embedding (one short string) is cheap and fine in-process. Bulk
embedding belongs in the ingestion job (already separate: `python -m rag.ingest`). A
dedicated/remote embedding service is a future `Embedder` implementation — no other code
changes.

## 4. Ingestion idempotency — 🟢 done; incremental/delete — 🔴 later

**Done:** ingestion is now **idempotent** — `ChromaVectorStore.add` uses `upsert`, so
re-running `python -m rag.ingest` overwrites by id instead of erroring/duplicating.

**Still a gap:** no "delete docs that were removed from the source," no incremental
(changed-only) indexing, no content-hash dedup. At scale, ingestion should be its own
scheduled pipeline with diff/delete semantics, fully decoupled from serving.

## 5. LLM (Groq) resilience — 🔴 (deferred by choice)

**Now:** `GroqGenerator` makes a single call. Phase 1 specifies returning a clear error
(never a fabricated answer) on failure, but there is **no retry/backoff, no timeout, no
provider fallback, no answer caching, no streaming.**

**Why it matters:** the free tier *will* rate-limit (429) under any real load; Groq is the
single biggest external-dependency risk.

**Mitigation (deferred):** add timeout + retry-with-backoff inside `GroqGenerator` (behind
the `Generator` seam — contained), then a provider fallback chain + caching. Deliberately
not done yet to keep focus on retrieval; it's a small, contained add when needed.

## 6. Retrieval quality — 🟡 measured (Phase 3/3.5); some levers remain

**Done:** Phase 3 built the eval harness; Phase 3.5 hardened the corpus to 17 docs in
overlapping clusters + 40 labeled questions and measured dense/sparse/hybrid
(recall@k, MRR, chunk-level span recall). The eval-driven loop already paid off:
it exposed BM25's lack of stemming (`password` ≠ `passwords`) as a real regression,
which was fixed by stemming the tokenizer — hybrid is now strictly best on the set.

**Still open:** fixed-character chunking splits mid-sentence; no cross-encoder
**reranking** stage (the usual next quality lever); `candidate_k` and the RRF `k`
constant remain reasonable-but-unswept defaults. The metrics are also near-ceiling on
this clean synthetic corpus — a larger/noisier real corpus would stress them more.
The harness is in place to tune any of these with data rather than guesses.

## 7. Observability — 🟢 done (Phase 4)

**Now (delivered in Phase 4):** structured JSON logging, per-stage timing (retrieval ms
vs generation ms), and Prometheus `/metrics`. Grafana dashboards get stood up during
Phase 6 when there's a cluster to scrape from.

## 8. Cold start / readiness — 🟢 done (Phase 6a)

**Now (delivered in Phase 6a):** Kubernetes readiness probe on `/health` gates traffic
until the model and BM25 index are loaded (liveness probe restarts a wedged process);
an initContainer holds the api until the ingest Job has produced the index. Basic
resource requests/limits are set (not yet load-benchmarked).

## 9. No access control / multi-tenancy — 🔴 (out of scope)

**Now:** any user can retrieve any chunk. For *internal* docs this is a real concern
(per-team/per-doc permissions).

**Mitigation (future):** retrieval-time metadata filtering by the caller's allowed
sources, plus the API-key auth from Phase 7. Out of scope for the learning corpus.

## 10. Packaging / reproducible deploys — 🟢 done (Phase 5)

**Now (delivered in Phase 5):** multi-stage Docker images for API and frontend;
`docker compose up` runs the whole stack — a one-shot `ingest` service builds the
Chroma index into a named volume (the compose analogue of a k8s init-container/Job),
`api` starts only after ingest succeeds (healthcheck-gated), nginx serves the Angular
UI and reverse-proxies `/api/*` so the browser sees a single origin (no CORS).
The embedding model is **baked into the image** (CPU-only torch) — right for a ~90 MB
model; Phase 6 contrasts this with the runtime model-cache pattern big pipelines use.

**Remaining:** no image registry/CI, no TLS — not needed for a local learning stack;
k8s manifests are Phase 6.

---

## Summary: gap → owning phase

| # | Gap | Status | Where it's fixed |
|---|-----|--------|------------------|
| 1 | In-memory BM25 | 🔴 | Phase 6 (Qdrant sparse) |
| 2 | Single-node Chroma | 🔴 | Phase 6 (Qdrant server) |
| 3 | In-process CPU embeddings | 🟡 | later (`Embedder` swap) |
| 4 | Ingestion idempotency / incremental | 🟢 / 🔴 | done / later pipeline |
| 5 | LLM resilience | 🔴 | deferred (`Generator` swap) |
| 6 | Retrieval quality tuning | 🔴 | Phase 3 (eval first) |
| 7 | Observability | 🟢 | Phase 4 (done) |
| 8 | Cold start / readiness | 🟢 | Phase 6a (probes, done) |
| 9 | Access control | 🔴 | future (+ Phase 7 auth) |
| 10 | Packaging / reproducible deploys | 🟢 | Phase 5 (Docker, done) |

**Design principle that makes all of this incremental:** every external concern sits
behind an interface (`Embedder`, `VectorStore`, `Generator`, `SearchRetriever`). Hardening
means swapping an implementation, not rewriting the pipeline.
