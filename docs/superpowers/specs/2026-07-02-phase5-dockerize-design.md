# RAG Phase 5 — Dockerize API + Frontend (Design)

**Status:** approved (brainstorm complete, 2026-07-02).

**Goal:** One `docker compose up` brings up the whole stack — build the corpus index, start the FastAPI backend, and serve the Angular UI through nginx — reachable at a single origin (`http://localhost:8080`). No host Python/Node required to run the app.

**Why:** Phase 5 of a learning-first portfolio RAG build. This phase teaches multi-stage image builds, a reverse-proxy single-origin topology, one-shot data-loading as a separate service (the compose analogue of a k8s init-container/Job), and named-volume persistence — all of which set up Phase 6 (Kubernetes). See `memory/rag-project-state.md`.

---

## Decisions (locked during brainstorming)

1. **Frontend ↔ backend wiring: nginx reverse proxy.** `web` (nginx) serves the Angular static build AND proxies `/api/*` → `api:8000`. Single origin ⇒ CORS is no longer needed on the Docker path. Mirrors a k8s Ingress — the bridge to Phase 6.
2. **Embedding model: baked into the backend image.** `all-MiniLM-L6-v2` (~90 MB) is downloaded during `docker build` into the image's HF cache layer. Reliable, offline, fast-boot demo. The runtime/PVC model-cache pattern (what *large* pipelines use) is deferred to Phase 6 as a deliberate teaching contrast.
3. **Chroma index: one-shot `ingest` service.** A compose service runs `python -m rag.ingest` into a shared named volume, then exits; `api` mounts the same volume and waits for ingest to complete successfully. Re-runnable; mirrors a k8s init-container/Job. Clean separation of data-loading from serving.

Supporting choices:
- **Ports:** only `web` publishes (`8080:80`). `api` stays internal to the compose network (more production-like; browser never touches it directly). compose includes a **commented-out** `8000:8000` publish on `api` for optional debugging/Swagger access.
- **Base images:** backend `python:3.14-slim` (matches the proven host interpreter); frontend build `node:22-alpine`, serve `nginx:alpine`.

---

## Architecture / Topology

```
┌──────────┐    /             ┌───────────────────────┐
│ browser  │ ───────────────▶ │ web  (nginx:alpine)   │  publishes 8080:80
└──────────┘   /api/query     │  - Angular static     │
                    │         │  - proxy /api/ → api  │
                    └────────▶ └───────────┬───────────┘
                                           │ internal network only
                               ┌───────────▼───────────┐
                               │ api (FastAPI/uvicorn) │  :8000, not published
                               │  model baked in image │
                               │  reads chroma_data vol│
                               └───────────┬───────────┘
                                           │ shares volume
                               ┌───────────▼───────────┐
                               │ ingest (one-shot)     │  runs python -m rag.ingest,
                               │  writes chroma_data    │  exits 0; api waits for it
                               └───────────────────────┘
   named volume: chroma_data  → mounted at /app/.chroma by both ingest + api
```

**Startup ordering (compose conditions):**
- `api.depends_on: ingest` with `condition: service_completed_successfully`.
- `web.depends_on: api` with `condition: service_healthy`.
- `ingest` uses `restart: "no"` (one-shot). Re-running ingestion = `docker compose run --rm ingest`.

---

## Components

### 1. Backend image — `Dockerfile` (repo root, multi-stage)

- **builder stage** (`python:3.14-slim`): install OS build deps if needed, `pip install -r requirements.txt`, then bake the model:
  `RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"`
  (downloads into the HF cache dir, e.g. `/root/.cache/huggingface` or a pinned `HF_HOME`).
- **runtime stage** (`python:3.14-slim`): copy installed site-packages + the HF model cache + `rag/`, `docs/`, `eval/`. Create a non-root user. Set `HF_HOME` to a copied cache path so no runtime download occurs. `WORKDIR /app`.
- Default `CMD`: `uvicorn rag.api:app --host 0.0.0.0 --port 8000`. The `ingest` service overrides `command:` to `python -m rag.ingest`, reusing the same image.

**⚠️ Build risk to verify FIRST (task 0):** confirm `torch` / `sentence-transformers` resolve cp314 wheels inside `python:3.14-slim`. The host venv works on 3.14, but the container is a clean environment. If wheels are unavailable, fall back to `python:3.12-slim` for the image and record the deviation in the plan + `rag-project-state.md`. This is the single decision that could force a base-image change.

### 2. Frontend image — `frontend/Dockerfile` (multi-stage)

- **build stage** (`node:22-alpine`): `npm ci`, then `node node_modules/@angular/cli/bin/ng.js build` (or `npm run build`; container Node ≥ CLI requirement, sidestepping the host 24.14.1 < 24.15 constraint). Output at `dist/frontend/browser/`.
- **serve stage** (`nginx:alpine`): copy `dist/frontend/browser/*` → `/usr/share/nginx/html`; copy custom `frontend/nginx.conf`.

### 3. nginx config — `frontend/nginx.conf`

- `location / { try_files $uri $uri/ /index.html; }` — SPA fallback so client-side routing works.
- `location /api/ { proxy_pass http://api:8000/; }` — strips `/api` prefix; `/api/query` → backend `/query`, `/api/health` → `/health`. (Trailing slash on `proxy_pass` performs the prefix strip.)
- Standard `proxy_set_header` lines (Host, X-Forwarded-For/Proto).

### 4. Code changes (single source of truth for the API URL)

- **`frontend/src/app/rag.service.ts`**: change `apiUrl` from `http://localhost:8000/query` to the **relative** `/api/query`. Update the stale CORS comment.
- **`frontend/proxy.conf.json`** (NEW): map `/api` → `http://localhost:8000` for local `ng serve` dev parity, and wire it in (`angular.json` serve options `proxyConfig`, or documented `ng serve --proxy-config`). Both dev and prod then use the same relative URL — the dev proxy mirrors the prod nginx proxy.
- **`rag/api.py` CORS**: left as-is (allows `:4200`). Redundant for the Docker single-origin path but harmless, and still serves the local `ng serve` dev flow. No change.

### 5. Supporting files

- **`compose.yaml`** (repo root): 3 services (`ingest`, `api`, `web`), `chroma_data` named volume, `env_file: .env` on `api` (and `ingest` — harmless; ingestion only needs embeddings, not Groq) for `GROQ_API_KEY`, healthcheck on `api` hitting `/health`.
- **`.dockerignore`** (repo root) + **`frontend/.dockerignore`**: exclude `.venv`, `.chroma`, `node_modules`, `dist`, `.git`, `__pycache__`, `.pytest_cache`, `*.pyc`, the Obsidian vault path if it would bloat context.
- **`.env.example`**: confirm it documents `GROQ_API_KEY` (and any new vars like `HF_HOME`, `CHROMA_DIR` if surfaced). Real `.env` stays gitignored; compose reads it.

---

## Data flow (runtime)

1. `docker compose up` → `ingest` starts, runs `python -m rag.ingest`, reads `docs/company/*` (17 docs), embeds with the baked-in model, writes Chroma index to `chroma_data:/app/.chroma`, exits 0.
2. `api` starts (after ingest success), loads the same volume, builds the in-memory BM25 index from `store.all_chunks()`, serves on `:8000`, `/health` goes green.
3. `web` starts (after api healthy), serves Angular; browser requests to `/api/query` are proxied to `api:8000/query`.
4. Browser POST `/api/query` → nginx → FastAPI `QueryService` (hybrid retrieve → Groq generate → citations) → JSON with answer, sources, timings.

---

## Error handling / edge cases

- **ingest fails** (e.g., missing docs) → non-zero exit → `api` never starts (condition unmet). Surfaced in `docker compose up` logs. Fix: correct env/docs, re-run.
- **Empty/partial volume** → not a concern because `api` waits for `service_completed_successfully`, not just started.
- **Missing `GROQ_API_KEY`** → `/query` will fail at generate time with the app's existing error path; `/health` still green (health doesn't call Groq). Document that a real key in `.env` is required for answers.
- **cp314 wheel gap** → handled by task 0 (base-image fallback), see build risk above.

---

## Testing / verification (infra ⇒ smoke checks, not unit tests)

This phase adds no application logic, so verification is build + runtime smoke tests, plus confirming existing tests still pass after the `rag.service.ts` edit:

1. `docker compose build` succeeds (proves the wheel/model-bake risk resolved).
2. `docker compose up` → `ingest` exits 0; `api` reaches healthy.
3. `curl http://localhost:8080/api/health` → ok.
4. `curl -X POST http://localhost:8080/api/query -H 'content-type: application/json' -d '{"question":"..."}'` → answer with citations + timings (requires real `GROQ_API_KEY`).
5. Browser at `http://localhost:8080` → query returns answer + source chips + timings.
6. `./.venv/Scripts/python.exe -m pytest -q` → still 64 passed (frontend edit doesn't touch backend; confirm nothing regressed).

---

## Out of scope (YAGNI / later phases)

- Kubernetes manifests, PVCs, probes, the PVC-mounted model cache → **Phase 6**.
- Swapping Chroma → Qdrant → **Phase 6**.
- API-key auth on the backend → **Phase 7**.
- Image publishing to a registry, CI pipeline, TLS/HTTPS → not needed for local demo.
- Multi-arch builds, image size micro-optimization beyond multi-stage → not needed.

---

## Deliverables

| File | Change |
|---|---|
| `Dockerfile` | NEW — multi-stage backend image, model baked in |
| `frontend/Dockerfile` | NEW — multi-stage Angular build → nginx serve |
| `frontend/nginx.conf` | NEW — static + `/api/` reverse proxy + SPA fallback |
| `frontend/proxy.conf.json` | NEW — dev proxy `/api` → localhost:8000 |
| `frontend/src/app/rag.service.ts` | MODIFY — relative `/api/query` URL |
| `frontend/angular.json` | MODIFY — wire proxyConfig into serve (if chosen over CLI flag) |
| `compose.yaml` | NEW — ingest + api + web, chroma_data volume, env_file, healthcheck |
| `.dockerignore`, `frontend/.dockerignore` | NEW |
| `.env.example` | VERIFY/UPDATE |
| `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md`, `memory/rag-project-state.md` | UPDATE at phase end |
