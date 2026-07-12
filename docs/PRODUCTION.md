# Production & Scaling Considerations

This is a **learning-first** project, built as a correct, well-tested, well-seamed
system — not a hardened production service. This document is honest about the gaps,
why each is acceptable *now*, and where it gets addressed. Most fixes are
**implementation swaps behind existing interfaces**, not rewrites — that is the whole
point of the `Embedder` / `VectorStore` / `Generator` / `SearchRetriever` seams.

Legend: 🟢 done · 🟡 partially mitigated · 🔴 known gap (with a plan).

---

## 1. Sparse (BM25) index is in-memory and per-process — 🟢 done (Phase 6b)

**Was:** `KeywordIndex` loaded every chunk into RAM and tokenized it at startup — N API
replicas meant N copies, drift on re-ingest, and slow rebuilds on every boot.

**Now (Phase 6b):** on the Qdrant backend, sparse search is **server-side**. Each chunk
carries a Qdrant sparse vector `{crc32(stemmed-term): tf}` (same stemmed tokenizer as
before), stored with `modifier=Idf` so Qdrant computes IDF collection-wide at query time.
`QdrantHybridRetriever` issues one Query API call that fuses dense + sparse with **RRF
server-side** — it holds no index, so the api pod is stateless. Dropped in behind the
**`SearchRetriever`** seam with zero changes to `QueryService`/the API. Eval proves parity:
Qdrant hybrid matches the Chroma+BM25 baseline exactly (R@1/R@3/R@5/span@3/MRR all 1.000).

**Trade-off (honest):** the server-side sparse is TF·IDF, not full BM25 (no k1 saturation /
length-norm); on this corpus that's identical in the eval. The in-memory `KeywordIndex`
remains for the default local Chroma path (learning the algorithm end to end).

## 2. ChromaDB file-mode is single-node — 🟢 done (Phase 6b)

**Was:** `ChromaVectorStore` used a local `PersistentClient` (embedded DB, single-writer
file) — impossible to share across pods, no replication.

**Now (Phase 6b):** `QdrantVectorStore` (a new implementation of the existing `VectorStore`
Protocol) talks to **Qdrant** as a networked server, deployed as a **StatefulSet + PVC**.
Retrieval state now lives outside the api pod, so the api runs **`replicas: 2`** in k8s.
Chroma is retained as the zero-infra local default (config: `RETRIEVAL_BACKEND=chroma|qdrant`).

**New failure mode (honest):** closing #1/#2 replaced two *embedded* concerns with a hard
runtime dependency — on the `qdrant` backend the api cannot serve if Qdrant is unreachable
(the client has no timeout/retry yet, so a Qdrant blip surfaces as a 500). The k8s init flow
gates each api replica on a **populated** `docs` collection (`points_count > 0`) so a replica
never serves an empty index. Client resilience (timeout + retry, mirroring the deferred
`GroqGenerator` hardening in #5) is the natural next step.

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

## 7. Observability — 🟢 done (Phase 4 metrics; Phase 6c dashboards)

**Now (delivered in Phase 4 + 6c):** structured JSON logging, per-stage timing (retrieval
ms vs generation ms), and Prometheus `/metrics`. **Phase 6c stood up Prometheus + Grafana
in-cluster**: Prometheus scrapes both `rag-api` pods via annotation-based discovery, and
Grafana serves a provisioned "RAG Overview" dashboard (query rate, refusal %, retrieval/
generation latency, HTTP overview, target health), reachable through the ingress at
`/grafana` and `/prometheus`.

**Remaining gap:** this is a local, same-namespace, learning setup — not production-grade.
A real deployment needs a separate `monitoring` namespace + `kube-prometheus-stack` (Helm)
instead of hand-rolled manifests, a Prometheus **PVC** with real retention (today it's
`emptyDir` — restart wipes history), **real Grafana auth** (today it's anonymous-admin),
**Alertmanager + alert rules** (nothing pages today), Qdrant `/metrics` scraping (not yet
exposed), and node/kube-state metrics for cluster-level visibility.

## 8. Cold start / readiness — 🟢 done (Phase 6a)

**Now (delivered in Phase 6a):** Kubernetes readiness probe on `/health` gates traffic
until the model and BM25 index are loaded (liveness probe restarts a wedged process);
an initContainer holds the api until the ingest Job has produced the index. Basic
resource requests/limits are set (not yet load-benchmarked).

## 9. No access control / multi-tenancy — 🟡 (Phase 7: app-level auth)

**Now (delivered in Phase 7):** app-level authentication — users seeded via config
(`RAG_USERS`, bcrypt hashes; no signup/DB), stateless HS256 JWT (`RAG_JWT_SECRET`,
default 8 h expiry), `/query` requires a Bearer token while `/health`/`/metrics` stay
open; Angular login page + HTTP interceptor + route guard.

**Honest gaps:** no registration or user DB (env-seeded only), no refresh tokens or
revocation, no roles/multi-tenancy — any logged-in user retrieves any chunk (per-team/
per-doc permissions via retrieval-time metadata filtering remain future), token in
`localStorage` (XSS-readable), no login rate-limit/lockout, Grafana/Prometheus still
unauthenticated.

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
| 1 | In-memory BM25 | 🟢 | Phase 6b (Qdrant server-side sparse, done) |
| 2 | Single-node Chroma | 🟢 | Phase 6b (Qdrant StatefulSet, api replicas:2, done) |
| 3 | In-process CPU embeddings | 🟡 | later (`Embedder` swap) |
| 4 | Ingestion idempotency / incremental | 🟢 / 🔴 | done / later pipeline |
| 5 | LLM resilience | 🔴 | deferred (`Generator` swap) |
| 6 | Retrieval quality tuning | 🔴 | Phase 3 (eval first) |
| 7 | Observability | 🟢 | Phase 4 metrics + Phase 6c dashboards (done); prod-grade monitoring stack later |
| 8 | Cold start / readiness | 🟢 | Phase 6a (probes, done) |
| 9 | Access control | 🟡 | Phase 7 app-level auth (seeded users + JWT, done); roles/multi-tenancy future |
| 10 | Packaging / reproducible deploys | 🟢 | Phase 5 (Docker, done) |

**Design principle that makes all of this incremental:** every external concern sits
behind an interface (`Embedder`, `VectorStore`, `Generator`, `SearchRetriever`). Hardening
means swapping an implementation, not rewriting the pipeline.
