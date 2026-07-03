# RAG Phase 5 — Dockerize API + Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Package the RAG stack so one `docker compose up` builds the corpus index, runs the FastAPI backend, and serves the Angular UI through nginx at a single origin (`http://localhost:8080`), with no host Python/Node needed.

**Architecture:** Three compose services sharing one named volume. `ingest` (one-shot) runs `python -m rag.ingest` into `chroma_data`, then exits; `api` (FastAPI, embedding model baked into its image) mounts the same volume and serves `:8000` internally; `web` (nginx) serves the Angular static build and reverse-proxies `/api/*` → `api:8000`. Single origin removes CORS from the Docker path. This mirrors a k8s init-container + Deployment + Ingress, setting up Phase 6.

**Tech Stack:** Docker 29.x + Compose v5, multi-stage Dockerfiles, `python:3.14-slim`, `node:22-alpine`, `nginx:alpine`, existing stack (FastAPI, ChromaDB 1.5.x, sentence-transformers 3.x, Angular 19).

## Global Constraints

- **Repo root:** `C:/Users/abd/Desktop/RAG hybrid Search/.claude/worktrees/trusting-faraday-3a22be` (this worktree). Windows host; Docker Desktop (Linux containers). Run pytest with `./.venv/Scripts/python.exe -m pytest ...`.
- **Commit per task** on the current branch. End every commit message with:
  `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. Never push unless asked.
- **Native Write/Edit** for all files. No new app logic — this phase is infra + a one-line frontend URL change; "tests" here are build/run smoke checks with exact expected output.
- **Backend image base:** `python:3.14-slim` (matches the proven host interpreter) — **unless Task 0 proves cp314 wheels are unavailable**, in which case fall back to `python:3.12-slim` everywhere and record the deviation.
- **CPU-only torch** in the backend image: every `pip install -r requirements.txt` in a Dockerfile MUST use `--extra-index-url https://download.pytorch.org/whl/cpu` (Task 0 found the default index pulls the CUDA build — 5+ GB of nvidia/triton wheels — for a CPU-only workload).
- **Embedding model baked into the backend image** (`all-MiniLM-L6-v2`); no runtime model download. **Web is the only service that publishes a port** (`8080:80`); `api` stays internal.
- **Do NOT touch** `docs/vault/` (user's Obsidian vault) — exclude it from build context.

---

## File Structure (this phase)

```
Dockerfile                         # NEW: multi-stage backend image, model baked in
.dockerignore                      # NEW: root build-context excludes
compose.yaml                       # NEW: ingest + api + web, chroma_data volume
frontend/
  Dockerfile                       # NEW: node build stage -> nginx serve stage
  nginx.conf                       # NEW: static + /api/ reverse proxy + SPA fallback
  proxy.conf.json                  # NEW: dev-server proxy /api -> localhost:8000
  .dockerignore                    # NEW: node_modules/dist excludes
  package-lock.json                # NEW (generated): reproducible npm ci
  angular.json                     # MODIFY: add serve proxyConfig option
  src/app/rag.service.ts           # MODIFY: apiUrl -> relative /api/query
docs/PRODUCTION.md                 # MODIFY (Task 6): mark Docker gap closed
docs/learning/rag-tutor-brief.md   # MODIFY (Task 6): Phase 5 status
```

Memory `rag-project-state.md` is updated at phase end (outside the worktree, Task 6).

---

## Existing code/facts this builds on (do NOT rewrite)

- `rag/ingest.py`: `main()` reads `Settings.from_env()`, ingests `settings.docs_dir` (default `docs/company`, 17 files) into `ChromaVectorStore(persist_dir=settings.chroma_dir)` (default `.chroma`). Prints `Ingested N chunks ...`.
- `rag/config.py`: env vars `GROQ_API_KEY`, `GROQ_MODEL`, `EMBEDDING_MODEL` (default `all-MiniLM-L6-v2`), `CHROMA_DIR` (default `.chroma`), `DOCS_DIR` (default `docs/company`), `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`.
- `rag/api.py`: `app = FastAPI(...)`; `GET /health` → `{"status":"ok"}` (no Groq call); `POST /query`. CORS allows `http://localhost:4200` (leave as-is).
- `frontend/angular.json`: `outputPath: dist/frontend` (Angular 19 emits browser bundle to `dist/frontend/browser/`); `serve` target has `configurations` but no `options` block yet.
- `frontend/src/app/rag.service.ts:15`: `private readonly apiUrl = 'http://localhost:8000/query';`.
- No `frontend/package-lock.json` exists yet.

---

## Task 0: Spike — verify cp314 wheels build in `python:3.14-slim`

**Goal:** De-risk the one thing that could change the base image before writing the real Dockerfile. No files committed; this is a throwaway probe.

**Files:** none (scratch only).

- [ ] **Step 1: Probe the wheel install in a clean container**

Run (from repo root):
```bash
docker run --rm -v "$(pwd)/requirements.txt:/tmp/requirements.txt:ro" python:3.14-slim \
  sh -c "pip install --no-cache-dir -r /tmp/requirements.txt && python -c 'import torch, sentence_transformers; print(\"OK\", torch.__version__)'"
```
Expected: ends with `OK <version>` and exit 0.

- [ ] **Step 2: Decide base image**

- If Step 1 printed `OK` → keep `python:3.14-slim` throughout the plan.
- If it failed on a `torch`/`sentence-transformers` wheel (no cp314 wheel, or a build error) → **substitute `python:3.12-slim` for `python:3.14-slim` in every Dockerfile stage below**, and note the deviation in the Task 6 memory update. Do NOT proceed with 3.14 if this fails.

No commit (nothing created).

---

## Task 1: Backend image + root `.dockerignore`

**Files:**
- Create: `.dockerignore`
- Create: `Dockerfile`
- Test: build + smoke-run the image directly (no compose yet)

**Interfaces:**
- Produces: image tag `rag-backend:latest` with (a) all deps installed in `/opt/venv`, (b) `all-MiniLM-L6-v2` baked into `HF_HOME=/opt/hf-cache`, (c) `rag/`, `docs/company/`, `eval/` at `/app`, (d) a writable `/app/.chroma` owned by `appuser`, (e) `CMD` = uvicorn on `0.0.0.0:8000`, (f) a `/health` HEALTHCHECK. Consumed by Task 2 (`ingest`, `api`).

- [ ] **Step 1: Write `.dockerignore`**

```
.venv/
.chroma/
__pycache__/
*.pyc
*.egg-info/
.git/
.gitignore
.pytest_cache/
.env
node_modules/
dist/
frontend/node_modules/
frontend/dist/
frontend/.angular/
docs/vault/
docs/superpowers/
```
(`docs/company/` and `eval/` are intentionally NOT ignored — the image needs them.)

- [ ] **Step 2: Write `Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1

# ---- builder: install deps + bake the embedding model ----
FROM python:3.14-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf-cache
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
# CPU-only torch: without the extra index, pip pulls the CUDA build (~5+ GB of nvidia/triton wheels)
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
# bake all-MiniLM-L6-v2 into /opt/hf-cache so runtime never downloads
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# ---- runtime: slim image, no build tools ----
FROM python:3.14-slim
ENV HF_HOME=/opt/hf-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/hf-cache /opt/hf-cache
WORKDIR /app
COPY rag/ ./rag/
COPY docs/company/ ./docs/company/
COPY eval/ ./eval/
# non-root user; pre-create the chroma dir so the fresh named volume inherits its ownership
RUN useradd --create-home appuser \
    && mkdir -p /app/.chroma \
    && chown -R appuser:appuser /app /opt/hf-cache
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=40s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
CMD ["uvicorn", "rag.api:app", "--host", "0.0.0.0", "--port", "8000"]
```
> If Task 0 forced a fallback, replace both `python:3.14-slim` lines with `python:3.12-slim`.

- [ ] **Step 3: Build the image**

Run: `docker build -t rag-backend:latest .`
Expected: `naming to docker.io/library/rag-backend:latest ... DONE`, exit 0. (First build is slow — torch download.)

- [ ] **Step 4: Smoke-test that the model is baked (no network) and app imports**

Run:
```bash
docker run --rm --network none rag-backend:latest \
  python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2'); import rag.api; print('BAKED+IMPORT OK')"
```
Expected: prints `BAKED+IMPORT OK`, exit 0. (`--network none` proves no runtime download; if it hangs/fails trying to reach huggingface, the bake didn't land — fix `HF_HOME` before continuing.)

- [ ] **Step 5: Commit**

```bash
git add .dockerignore Dockerfile
git commit -m "feat: backend Docker image (multi-stage, model baked into HF cache)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: compose — `ingest` + `api` + volume + healthcheck

**Files:**
- Create: `compose.yaml`
- Test: `docker compose up` → ingest exits 0, api becomes healthy

**Interfaces:**
- Consumes: `rag-backend:latest` (Task 1), `.env` with `GROQ_API_KEY`.
- Produces: named volume `chroma_data` populated with the Chroma index at `/app/.chroma`; a healthy `api` service on the internal network as hostname `api:8000`. Consumed by Task 4 (`web` proxies to `api`).

- [ ] **Step 1: Ensure `.env` exists with a real key**

Run: `test -f .env && grep -q GROQ_API_KEY .env && echo "env ok" || echo "MISSING .env or GROQ_API_KEY"`
Expected: `env ok`. If missing, copy `.env.example` → `.env` and add a real `GROQ_API_KEY` before continuing (queries need it; ingest does not).

- [ ] **Step 2: Write `compose.yaml`**

```yaml
name: rag-hybrid-search

services:
  # one-shot: build the Chroma index into the shared volume, then exit
  ingest:
    build:
      context: .
      dockerfile: Dockerfile
    image: rag-backend:latest
    command: ["python", "-m", "rag.ingest"]
    env_file: [.env]
    environment:
      HF_HUB_OFFLINE: "1"   # model is baked into the image; skip HF freshness checks (minutes of retries when egress is blocked)
    volumes:
      - chroma_data:/app/.chroma
    restart: "no"

  # FastAPI backend; starts only after ingest completes successfully
  api:
    image: rag-backend:latest
    depends_on:
      ingest:
        condition: service_completed_successfully
    env_file: [.env]
    environment:
      HF_HUB_OFFLINE: "1"   # model is baked into the image; skip HF freshness checks
    volumes:
      - chroma_data:/app/.chroma
    # ports:
    #   - "8000:8000"   # uncomment for direct API / Swagger (/docs) debugging
    restart: unless-stopped

volumes:
  chroma_data:
```
> `web` is added in Task 4. `ingest` carries the `build:` so `docker compose build` produces `rag-backend:latest`, which `api` reuses.

- [ ] **Step 3: Build via compose**

Run: `docker compose build`
Expected: builds `ingest` (tags `rag-backend:latest`), exit 0.

- [ ] **Step 4: Bring up ingest + api and verify ordering + health**

Run: `docker compose up -d`
Then: `docker compose logs ingest`
Expected in ingest logs: `Ingested 34 chunks from docs/company into .chroma` (chunk count may differ slightly if the corpus changed — nonzero is what matters), and ingest exited 0.

Then wait for health: `docker compose ps`
Expected: `api` shows `running (healthy)` within ~40s.

- [ ] **Step 5: Verify /health from inside the network (api not published)**

Run: `docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"`
Expected: `{"status":"ok"}`

- [ ] **Step 6: Tear down (keep the volume) and commit**

Run: `docker compose down`
Then:
```bash
git add compose.yaml
git commit -m "feat: compose ingest+api services with shared chroma volume

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Frontend — relative API URL, dev proxy, lockfile, image + nginx

**Files:**
- Modify: `frontend/src/app/rag.service.ts` (lines ~14-15)
- Create: `frontend/proxy.conf.json`
- Modify: `frontend/angular.json` (serve target — add `options.proxyConfig`)
- Create: `frontend/package-lock.json` (generated)
- Create: `frontend/nginx.conf`
- Create: `frontend/Dockerfile`
- Create: `frontend/.dockerignore`
- Test: `docker build` the frontend image → serves static + config valid

**Interfaces:**
- Consumes: nothing from other tasks at build time (nginx resolves `api` at runtime, provided by Task 2).
- Produces: an nginx image serving Angular at `/` and proxying `/api/` → `api:8000/`. Consumed by Task 4.

- [ ] **Step 1: Point the Angular service at the relative proxy path**

Edit `frontend/src/app/rag.service.ts`. Replace the comment + `apiUrl` line:

From:
```typescript
  // CORS is enabled on the API for http://localhost:4200 (see rag/api.py)
  private readonly apiUrl = 'http://localhost:8000/query';
```
To:
```typescript
  // Single-origin: nginx proxies /api/* -> backend in Docker; ng serve proxies via proxy.conf.json in dev.
  private readonly apiUrl = '/api/query';
```

- [ ] **Step 2: Create the dev-server proxy `frontend/proxy.conf.json`**

```json
{
  "/api": {
    "target": "http://localhost:8000",
    "secure": false,
    "changeOrigin": true,
    "pathRewrite": { "^/api": "" }
  }
}
```
(Strips `/api` so `ng serve` forwards `/api/query` → `http://localhost:8000/query`, matching the nginx behavior.)

- [ ] **Step 3: Wire the proxy into `frontend/angular.json` serve target**

Find the `"serve"` architect target (`"builder": "@angular-devkit/build-angular:dev-server"`). Add an `"options"` block before `"configurations"`:

From:
```json
        "serve": {
          "builder": "@angular-devkit/build-angular:dev-server",
          "configurations": {
```
To:
```json
        "serve": {
          "builder": "@angular-devkit/build-angular:dev-server",
          "options": {
            "proxyConfig": "proxy.conf.json"
          },
          "configurations": {
```

- [ ] **Step 4: Generate the lockfile for reproducible builds**

Run (from `frontend/`): `cd frontend && npm install --package-lock-only && cd ..`
Expected: `frontend/package-lock.json` created. Verify: `test -f frontend/package-lock.json && echo "lock ok"` → `lock ok`.
> If `npm install --package-lock-only` misbehaves on this host, run a full `npm install` instead (it also writes the lockfile), then continue.

- [ ] **Step 5: Write `frontend/nginx.conf`**

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    # reverse-proxy API calls to the backend service (trailing slash strips /api)
    location /api/ {
        proxy_pass http://api:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # SPA fallback so Angular client-side routing works on refresh
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

- [ ] **Step 6: Write `frontend/.dockerignore`**

```
node_modules
dist
.angular
.git
```

- [ ] **Step 7: Write `frontend/Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1

# ---- build the Angular app ----
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN node node_modules/@angular/cli/bin/ng.js build   # defaultConfiguration is production

# ---- serve static files via nginx + reverse proxy ----
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 80
```

- [ ] **Step 8: Build the frontend image**

Run: `docker build -t rag-frontend:latest ./frontend`
Expected: `ng build` succeeds (Application bundle generation complete), final `naming to ... rag-frontend:latest DONE`, exit 0.

- [ ] **Step 9: Smoke-test that nginx serves the app and config is valid**

nginx resolves the `proxy_pass http://api:8000/` hostname at startup, so the container
cannot run standalone — give it a throwaway network where the name `api` resolves
(the dummy doesn't need to listen; DNS resolution is all nginx needs to boot):

```bash
docker network create rag-fe-smoke
docker run --rm -d --name dummy-api --network rag-fe-smoke --network-alias api alpine sleep 60
docker run --rm -d --name rag-fe-test --network rag-fe-smoke -p 8081:80 rag-frontend:latest
sleep 2
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8081/
docker exec rag-fe-test nginx -t
docker rm -f rag-fe-test dummy-api
docker network rm rag-fe-smoke
```
Expected: HTTP `200` for `/`, and `nginx -t` prints `syntax is ok` / `test is successful`.
(The real `/api/` proxy path is exercised end-to-end in Task 4.)

- [ ] **Step 10: Confirm backend tests still green (frontend edit shouldn't touch them)**

Run: `./.venv/Scripts/python.exe -m pytest -q`
Expected: `64 passed` (live tests skipped), same as before.

- [ ] **Step 11: Commit**

```bash
git add frontend/src/app/rag.service.ts frontend/proxy.conf.json frontend/angular.json \
        frontend/package-lock.json frontend/nginx.conf frontend/Dockerfile frontend/.dockerignore
git commit -m "feat: frontend Docker image (nginx serve + /api reverse proxy), relative API URL + dev proxy

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: compose — add `web`, full-stack end-to-end smoke

**Files:**
- Modify: `compose.yaml` (add `web` service + its `build`)
- Test: full `docker compose up` → query works through nginx at `:8080`

**Interfaces:**
- Consumes: `api` healthy (Task 2), `rag-frontend` build (Task 3).
- Produces: the running stack; `http://localhost:8080` serves UI, `http://localhost:8080/api/*` reaches the backend.

- [ ] **Step 1: Add the `web` service to `compose.yaml`**

Insert this service after `api` (before the `volumes:` block):
```yaml
  # nginx: serves the Angular build and reverse-proxies /api/* to the backend
  web:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    image: rag-frontend:latest
    depends_on:
      api:
        condition: service_healthy
    ports:
      - "8080:80"
    restart: unless-stopped
```

- [ ] **Step 2: Build and bring up the whole stack**

Run: `docker compose up -d --build`
Then: `docker compose ps`
Expected: `ingest` exited (0), `api` `running (healthy)`, `web` `running`.

- [ ] **Step 3: Smoke-test /health through nginx**

Run: `curl -s http://localhost:8080/api/health`
Expected: `{"status":"ok"}`

- [ ] **Step 4: Smoke-test /query through nginx (real end-to-end, needs GROQ key)**

Run:
```bash
curl -s -X POST http://localhost:8080/api/query \
  -H 'content-type: application/json' \
  -d '{"question":"How many vacation days do employees get?"}'
```
Expected: JSON containing a non-empty `"answer"`, a `"sources"` array, and `"retrieval_ms"`/`"generation_ms"` timing fields.
> If this returns a 5xx/generation error, check `docker compose logs api` — most likely a missing/invalid `GROQ_API_KEY` in `.env`.

- [ ] **Step 5: (Manual, note for user) Browser check**

Note in the task output for the user to open `http://localhost:8080`, run a query, and confirm the answer, source chips, and timings render. (Not automatable here; the curl in Step 4 already proves the proxy + backend path.)

- [ ] **Step 6: Tear down and commit**

Run: `docker compose down`
Then:
```bash
git add compose.yaml
git commit -m "feat: add nginx web service; full stack via docker compose (8080)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: README run instructions

**Files:**
- Modify: `README.md` (add a "Run with Docker" section)
- Test: doc review only

**Interfaces:** none.

- [ ] **Step 1: Add a Docker section to `README.md`**

Add near the top-level usage instructions (adapt heading depth to match the file):
```markdown
## Run with Docker

Prerequisites: Docker + Docker Compose, and a `.env` with a real `GROQ_API_KEY`
(copy `.env.example`).

```bash
docker compose up --build        # builds images, ingests the corpus, starts the stack
# open http://localhost:8080
```

- The `ingest` service builds the Chroma index into the `chroma_data` volume, then exits.
- `api` (FastAPI) starts once ingestion completes and is reachable only inside the compose
  network. `web` (nginx) serves the Angular UI and proxies `/api/*` to the backend.
- Re-ingest after changing docs: `docker compose run --rm ingest`.
- Debug the API directly: uncomment the `8000:8000` port under `api` in `compose.yaml`,
  then browse `http://localhost:8000/docs`.
- Stop: `docker compose down` (add `-v` to also drop the indexed data).
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: how to run the stack with docker compose

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: Update living docs + memory (phase close-out)

**Files:**
- Modify: `docs/PRODUCTION.md` (mark the Docker/deployment gap closed → owned by Phase 5)
- Modify: `docs/learning/rag-tutor-brief.md` (status → Phase 5 complete)
- Modify: `C:\Users\abd\.claude\projects\C--Users-abd-Desktop-RAG-hybrid-Search\memory\rag-project-state.md` (Status: add Phase 5 ✅; Immediate next steps: drop Phase 5, promote Phase 6; add any Task-0 base-image deviation and the compose commands)
- Test: doc review only

**Interfaces:** none.

- [ ] **Step 1: Read each doc's current wording, then edit**

Read `docs/PRODUCTION.md` and `docs/learning/rag-tutor-brief.md`; update the Docker/deployment lines and the phase-status line to reflect Phase 5 done. Match existing phrasing/format (don't restructure).

- [ ] **Step 2: Update the memory file**

In `rag-project-state.md`: under **Status (phases)** add a `✅ Phase 5 — Dockerize` bullet summarizing the three-service compose (ingest/api/web), baked model, nginx `/api` proxy, `chroma_data` volume, run via `docker compose up` on `:8080`. Under **Immediate next steps** remove Phase 5 and make Phase 6 (Kubernetes) the head item. Add to **Key commands**: `docker compose up --build` (stack on :8080), `docker compose run --rm ingest` (re-ingest). If Task 0 fell back to 3.12, note it under **Environment gotchas**.

- [ ] **Step 3: Commit the in-repo docs (memory file is outside the repo)**

```bash
git add docs/PRODUCTION.md docs/learning/rag-tutor-brief.md
git commit -m "docs: Phase 5 (Dockerize) complete — status + production gap closed

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review (author checklist — completed)

**Spec coverage:** nginx reverse proxy (Task 3 nginx.conf + Task 4) ✓; baked model (Task 0 risk + Task 1) ✓; one-shot ingest service + shared volume (Task 2) ✓; web-only published port / api internal + commented debug port (Task 2/4 compose) ✓; relative API URL + dev proxy parity (Task 3) ✓; CORS left as-is (noted, no task needed) ✓; .dockerignore both contexts (Task 1/3) ✓; .env.example verify (Task 2 Step 1 checks `.env`; `.env.example` already documents `GROQ_API_KEY` per repo) ✓; verification smoke checks incl. pytest 64 (Task 3 Step 10, Task 4) ✓; docs/memory update (Task 5/6) ✓; out-of-scope (k8s, Qdrant, auth) correctly deferred ✓.

**Placeholder scan:** no TBD/TODO; every file has complete literal content; every command has expected output. ✓

**Type/name consistency:** image tags `rag-backend:latest` / `rag-frontend:latest`, service names `ingest`/`api`/`web`, volume `chroma_data`, mount `/app/.chroma`, `HF_HOME=/opt/hf-cache`, proxy path `/api/` → `api:8000/` are used identically across Tasks 1–4. ✓
