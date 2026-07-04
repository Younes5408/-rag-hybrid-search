# RAG Phase 6a — Existing Stack on Kubernetes (Design)

**Status:** approved (brainstorm complete, 2026-07-04).

**Goal:** Deploy the Phase 5 stack — unchanged images, Chroma as-is — onto the local
Docker Desktop Kubernetes cluster: Deployments/Services/Ingress, ConfigMap/Secret,
readiness+liveness probes, the ingest one-shot as a Job, PVC-backed storage, and the
runtime **model-cache PVC pattern** demonstrated on the ingest Job. Browser at
`http://localhost/`, API via `http://localhost/api/*`.

**Why:** Phase 6 is the user's main learning goal (Kubernetes). 6a teaches the core
k8s objects on a known-working app before 6b (Qdrant swap, closes PRODUCTION.md gaps
#1/#2) and 6c (Prometheus+Grafana). Docker Desktop's built-in cluster (v1.34, context
`docker-desktop`, verified live) is the target — zero install, shares the local image
store. kind/multi-node is deliberately deferred.

## Phase 6 decomposition (locked)

- **6a (this spec):** existing stack onto k8s. 
- **6b:** Qdrant swap — new `VectorStore`/`SearchRetriever` impls + tests + eval re-run,
  Qdrant StatefulSet+PVC, retire in-memory BM25, then multi-replica api becomes legal.
- **6c:** Prometheus + Grafana in-cluster scraping `/metrics`.
Each sub-phase gets its own spec → plan → execute cycle. PR #1 (Phase 5) was merged
to `main` before 6a started.

## Decisions (locked during brainstorming)

1. **Cluster: Docker Desktop Kubernetes** (context `docker-desktop`, single node,
   v1.34). Local images used directly (`imagePullPolicy: IfNotPresent`); no registry.
2. **Traffic: ingress-nginx controller + one Ingress resource.** `/` → web Service,
   `/api(/|$)(.*)` → api Service with rewrite. The web image keeps its internal `/api`
   proxy (unused in k8s) — image unchanged.
3. **Model handling: api keeps the baked model** (Phase 5 image, `HF_HUB_OFFLINE=1`);
   the **ingest Job demonstrates the runtime model-cache pattern**: `HF_HOME=/models`
   on a `model-cache` PVC, offline flag unset → first run downloads into the PVC,
   re-runs hit the cache. Both patterns visible side by side, zero new images.

Supporting choices (author's):
- **Namespace `rag`**; plain YAML manifests in `k8s/`, numbered for apply order; no
  Helm/kustomize in 6a (learning-first: read raw manifests).
- **Secret created imperatively** from `.env` (`kubectl create secret generic
  rag-secrets --from-env-file=...` documented in the README section) — never committed.
- **api replicas: 1, documented as a constraint** — embedded Chroma (single-writer
  file DB) + per-process in-memory BM25 forbid multi-replica; exactly PRODUCTION.md
  gaps #1/#2, removed by 6b.

## Architecture

```
browser ── http://localhost/ ──▶ ingress-nginx (LoadBalancer :80, Docker Desktop)
                                    │  Ingress "rag"
                    /               ▼               /api(/|$)(.*) → rewrite /$2
             Service rag-web (ClusterIP :80)   Service rag-api (ClusterIP :8000)
                    │                               │
             Deployment rag-web               Deployment rag-api (replicas: 1)
             [rag-frontend:latest]            [rag-backend:latest, baked model]
                                              initContainer: wait for index on PVC
                                              env: ConfigMap rag-config + Secret rag-secrets
                                              volume: chroma-data PVC → /app/.chroma
                                                    ▲
                                                    │ (written by)
                                              Job rag-ingest
                                              [rag-backend:latest, python -m rag.ingest]
                                              volumes: chroma-data PVC → /app/.chroma
                                                       model-cache PVC → /models (HF_HOME)
                                              env: HF_HUB_OFFLINE unset → downloads to PVC once
```

## Components (k8s/ manifest files)

| File | Object(s) | Key points |
|---|---|---|
| `k8s/00-namespace.yaml` | Namespace `rag` | everything below is namespaced |
| `k8s/01-config.yaml` | ConfigMap `rag-config` | GROQ_MODEL, EMBEDDING_MODEL, CHROMA_DIR, DOCS_DIR, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K (mirrors `.env.example` non-secrets) |
| *(imperative)* | Secret `rag-secrets` | `GROQ_API_KEY` from `.env`; command documented, secret never committed |
| `k8s/02-pvc.yaml` | PVC `chroma-data`, PVC `model-cache` | RWO (single node), default storageclass (hostpath) |
| `k8s/03-ingest-job.yaml` | Job `rag-ingest` | backend image, command `python -m rag.ingest`; mounts both PVCs; `HF_HOME=/models`, no offline flag → model-cache lesson; `backoffLimit` small; re-run = delete + re-apply (documented) |
| `k8s/04-api.yaml` | Deployment `rag-api` + Service `rag-api` | replicas 1 (documented why); baked model + `HF_HUB_OFFLINE=1`; envFrom ConfigMap+Secret; chroma-data mount; **initContainer** (busybox) waits until the Chroma index exists on the PVC (k8s's answer to compose `depends_on: service_completed_successfully`); readinessProbe `/health` (generous initialDelay/failureThreshold for ~25s model+BM25 load), livenessProbe `/health` slower cadence |
| `k8s/05-web.yaml` | Deployment `rag-web` + Service `rag-web` | frontend image unchanged; readiness on `/` |
| `k8s/06-ingress.yaml` | Ingress `rag` | ingress-nginx class; `/` → rag-web:80; `/api(/|$)(.*)` → rag-api:8000 with `rewrite-target: /$2` (k8s twin of the compose nginx trailing-slash strip) |

ingress-nginx controller itself: installed once via the official upstream manifest
(`kubectl apply -f <ingress-nginx cloud/deploy.yaml>`); pinned URL recorded in the
plan; not vendored into `k8s/`.

## Data flow (runtime)

1. `kubectl apply` namespace, config, PVCs; create Secret from `.env`.
2. Job `rag-ingest` runs: downloads model into `model-cache` PVC (first run only),
   reads `docs/company` (baked into image), writes Chroma index to `chroma-data` PVC,
   completes.
3. `rag-api` pod: initContainer sees the index → main container starts, loads baked
   model + builds BM25, readiness turns Ready → Service routes.
4. `rag-web` serves Angular; Ingress routes `/` and `/api/*`; browser query flows
   Ingress → rag-api → hybrid retrieve → Groq → cited answer.

## Error handling / edge cases

- **Job fails** (bad env, docs missing): Job shows Failed, api initContainer keeps
  waiting (api pod Pending-ish, visible via `kubectl describe`) — fix and re-apply Job.
- **Empty PVC + api starts anyway?** Prevented by the initContainer index check.
- **Placeholder GROQ key:** `/health` green, `/query` 500 at Groq — same accepted
  state as Phase 5; real-key e2e remains a user-side check.
- **Model download blocked in Job:** Job fails loudly (no offline fallback since
  cache is empty on first run) — retry when networked; subsequent runs are offline-safe.
- **Ingress rewrite mistakes:** verification includes both `/api/health` and a POST
  `/api/query` through the Ingress to catch path-rewrite regressions.

## Verification (smoke checks)

1. `kubectl apply` sequence → `kubectl get pods -n rag`: Job `Completed`, api `1/1
   Ready`, web `1/1 Ready`.
2. **Model-cache proof:** delete + re-apply the Job; second run's logs show no
   download (cache hit on the PVC).
3. `curl http://localhost/api/health` → `{"status":"ok"}` (through Ingress).
4. `curl -X POST http://localhost/api/query ...` → reaches FastAPI (Groq 401 until
   real key; with key: cited answer).
5. Browser `http://localhost/` → UI works end-to-end.
6. **Self-healing demo:** `kubectl delete pod -l app=rag-api -n rag` → Deployment
   recreates; readiness holds traffic until model+index loaded.
7. Backend pytest unchanged: `64 passed` (6a adds no app code).

## Out of scope (→ later sub-phases)

- Qdrant, multi-replica api, HPA → **6b**.
- Prometheus/Grafana, ServiceMonitor → **6c**.
- kind/multi-node, TLS, registry, resource limits tuning (basic requests/limits are
  set but not benchmarked), NetworkPolicies → later/stretch.

## Deliverables

| Path | Change |
|---|---|
| `k8s/00-namespace.yaml` … `k8s/06-ingress.yaml` | NEW — manifests per table above |
| `README.md` | MODIFY — "Run on Kubernetes" section (apply order, secret command, ingress-nginx install, re-ingest, teardown) |
| `docs/PRODUCTION.md` | MODIFY — gap #8 (cold start/readiness) → 🟢 probes done; note replicas:1 constraint under #1/#2 |
| `docs/learning/rag-tutor-brief.md`, memory | UPDATE at phase end |
