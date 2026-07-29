# RAG Hybrid Search Over Internal Docs

A learning-first, production-style Retrieval-Augmented Generation system. Phase 1
delivers a working vertical slice: ingest markdown docs, embed locally, store in
ChromaDB, retrieve top-k chunks, and generate a grounded, cited answer via Groq.

## Run with Docker (Phase 5)

Prerequisites: Docker + Docker Compose, and a `.env` with a real `GROQ_API_KEY`
(copy `.env.example`).

```bash
docker compose up --build        # builds images, ingests the corpus, starts the stack
# open http://localhost:8080
```

- A `qdrant` service (vector DB) starts first; the `ingest` service builds the index into
  Qdrant (`qdrant_data` volume), then exits. Retrieval is server-side hybrid (dense + sparse,
  RRF fused) — the api holds no local index. (Backend is config-selectable: compose sets
  `RETRIEVAL_BACKEND=qdrant`; the default is `chroma`.)
- `api` (FastAPI) starts once ingestion completes and is reachable only inside the compose
  network. `web` (nginx) serves the Angular UI and proxies `/api/*` to the backend.
- Re-ingest after changing docs: `docker compose run --rm ingest`.
- Debug the API directly: uncomment the `8000:8000` port under `api` in `compose.yaml`
  and set `RAG_ENABLE_DOCS=1` (Swagger `/docs` is off by default), then browse
  `http://localhost:8000/docs`.
- Stop: `docker compose down` (add `-v` to also drop the indexed data).

## Run on Kubernetes (Phase 6a + 6b)

Prerequisites: Docker Desktop with Kubernetes enabled (context `docker-desktop`),
the Phase 5 images built locally (`docker compose build`), and a `.env`.

Retrieval runs on **Qdrant** (Phase 6b): a `qdrant` StatefulSet + PVC (`k8s/07-qdrant.yaml`)
holds the dense + sparse index; the ConfigMap sets `RETRIEVAL_BACKEND=qdrant`. Because the
api pod is now stateless, it runs `replicas: 2`.

```bash
# one-time: ingress controller
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.13.3/deploy/static/provider/cloud/deploy.yaml
kubectl wait -n ingress-nginx --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=180s

# secrets (never committed): imports .env into the cluster
kubectl create secret generic rag-secrets -n rag --from-env-file=.env

kubectl apply -f k8s/          # namespace, config, PVCs, Job, api, web, ingress
kubectl wait -n rag --for=condition=complete job/rag-ingest --timeout=300s
kubectl rollout status deployment/rag-api -n rag
# open http://localhost/
```

- The ingest **Job** writes the index into **Qdrant** and demonstrates the runtime
  **model-cache pattern** (`HF_HOME` on a PVC — re-runs skip the embedding-model download).
  The api keeps the baked model — both patterns side by side.
- `rag-api` runs **replicas: 2**: retrieval state lives in Qdrant (not the pod), so
  multi-replica serving is legal — Phase 6b closed `docs/PRODUCTION.md` #1/#2.
- Note: the secret command needs the `rag` namespace to exist; on a fresh cluster run
  `kubectl apply -f k8s/00-namespace.yaml` first (or `kubectl apply -f k8s/` once, then
  create the secret and delete/re-apply the failed Job).
- Re-ingest: `kubectl delete job rag-ingest -n rag && kubectl apply -f k8s/03-ingest-job.yaml`.
- Updated the Groq key — or the Phase 7 auth vars (`RAG_JWT_SECRET`, `RAG_USERS`) — in
  `.env`? They all live in the same `rag-secrets` Secret; refresh the cluster copy:
  `kubectl delete secret rag-secrets -n rag && kubectl create secret generic rag-secrets -n rag --from-env-file=.env && kubectl rollout restart deployment/rag-api -n rag`.
- Teardown: `kubectl delete ns rag` (the ingress-nginx namespace too, to remove the controller).

### Pause / resume the stack (save local resources)

Kubernetes keeps every Deployment/StatefulSet at its configured replica count, so
stopping the containers directly (e.g. `docker stop`) just makes it relaunch them —
that's the reconciliation loop working as designed. The correct way to "stop" a k8s
workload is to tell it the desired replica count is 0; with nothing desired, there's
nothing to restart.

```powershell
.\scripts\k8s-pause.ps1     # scales rag-api, rag-web, qdrant, prometheus, grafana to 0
.\scripts\k8s-resume.ps1    # scales them back to the replicas in k8s/*.yaml, waits for rollout
```

- Nothing is deleted — the Qdrant index, dashboards, and secrets/config all live on
  their PVCs/ConfigMaps, so resuming needs no re-ingest.
- This does **not** touch self-healing: a Deployment/StatefulSet running at its normal
  replica count still replaces a crashed or deleted pod automatically (that's a
  property of any replicas > 0 workload, not something pausing disables). Only "stop
  everything" is manual; "recover from a crash while running" stays automatic.
- **First query after a full resume can be slow.** The embedder model is lazy-loaded
  on each `rag-api` replica's first `/query` call, not at `/health` — a cold pod
  under CPU load (e.g. this machine also running other Docker workloads) can take
  well over a minute per replica. The `rag` Ingress' `proxy-read-timeout`/
  `proxy-send-timeout` are set to 300s so a slow-but-succeeding first request isn't
  killed as a 504; every request after that is fast (cached in-process).
- Re-running `kubectl apply -f k8s/` while paused resets replicas to the YAML
  defaults and un-pauses everything — expected, since that's the same source of
  truth `k8s-resume.ps1` reads from.

### Monitoring (Phase 6c)

`kubectl apply -f k8s/` also brings up Prometheus + Grafana, scraping both `rag-api` pods.

- Grafana: `http://localhost/grafana` — the "RAG Overview" dashboard is
  **provisioned-as-code** (no clicking to build it): per-pod query rate, refusal %,
  retrieval/generation latency (p50/p95), HTTP overview, and targets-up.
- Prometheus: `http://localhost/prometheus` — check `Status > Targets` for the two
  scraped `rag-api` pods.
- Prometheus storage is `emptyDir` — a pod restart wipes history (no PVC yet).
- Grafana runs **anonymous-admin** (no login) — local learning cluster only, never
  production as-is.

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

## Web UI (Phase 4)

A dark, Linear-style Angular app (in `frontend/`) for asking questions in the browser.

```bash
# terminal 1 — API (CORS is enabled for http://localhost:4200)
uvicorn rag.api:app --reload

# terminal 2 — Angular dev server
cd frontend
node node_modules/@angular/cli/bin/ng.js serve   # or: npx ng serve
# open http://localhost:4200
```

The app calls the relative URL `/api/query`; in dev, `ng serve` proxies `/api/*`
to `http://localhost:8000` via `proxy.conf.json` (mirroring the nginx proxy used
in Docker).

The UI has **Search · History · Stats** tabs. Search shows the answer, source chips
(refusals flagged), and per-stage timings; History and Stats are kept client-side in
`localStorage` (last 50 queries, average timings, refusal rate) — no backend changes.
A `/` shortcut focuses the search box.

> **Node note:** Angular CLI v19 is used because Node 24.14.x is just below the
> latest CLI's required 24.15.0. On this setup `npm run`/`npx ng` may not resolve
> the local binary — invoke it directly with
> `node node_modules/@angular/cli/bin/ng.js <cmd>` (e.g. `build`, `serve`, `test`).

## Observability (Phase 4)

- `GET /metrics` exposes Prometheus metrics: HTTP request rate/latency plus custom
  `rag_queries_total`, `rag_refusals_total`, and the `rag_retrieval_seconds` /
  `rag_generation_seconds` stage histograms.
- Every query emits one structured JSON log line with stage timings and the refused flag.

## Authentication (Phase 7)

`/query` requires a `Bearer` JWT — `/health` and `/metrics` stay open (probes and
Prometheus keep working unauthenticated). Users are **seeded via config**; there is
no signup and no user database.

- Seed at least one user in `.env` (see `.env.example`): `RAG_USERS` is a JSON list of
  `{"username": ..., "password_hash": ...}` entries. Generate a bcrypt hash with
  `python -m rag.auth.hash <password>`. Set `RAG_JWT_SECRET` to a long random string.
- Login flow: the web UI redirects logged-out visitors to `/login`;
  `POST /auth/login` returns a stateless HS256 JWT (expiry `RAG_JWT_EXPIRE_MINUTES`,
  default 480). The Angular app stores it in `localStorage`, attaches it to `/api/*`
  requests, and a 401 clears it and redirects back to the login page.
- Docker/compose: the three vars flow from `.env` automatically (`env_file`).
- Kubernetes: they ride in the existing `rag-secrets` Secret — after changing them,
  re-create the secret from `.env` and restart `rag-api` (exact commands in the k8s
  section above).

## Tests

```bash
pytest                 # full offline backend suite (no API calls)
RUN_GROQ_LIVE=1 pytest -m live   # real-Groq integration tests (gated)

cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false   # Angular tests
# one-time: install the project-local headless Chrome the karma config prefers
# (falls back to $CHROME_BIN, then system Edge — but Edge headless proved flaky):
cd frontend && npx @puppeteer/browsers install chrome@stable --path .browsers
```
