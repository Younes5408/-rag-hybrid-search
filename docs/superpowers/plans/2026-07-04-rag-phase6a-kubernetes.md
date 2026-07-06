# RAG Phase 6a — Existing Stack on Kubernetes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy the Phase 5 stack unchanged (backend + frontend images, Chroma as-is) onto Docker Desktop's Kubernetes: namespace, ConfigMap/Secret, PVCs, ingest Job (with the runtime model-cache PVC lesson), probed api/web Deployments, Services, and ingress-nginx routing — browser at `http://localhost/`.

**Architecture:** compose → k8s translation: the one-shot `ingest` compose service becomes a **Job** writing the Chroma index to a `chroma-data` PVC (and demonstrating the model-cache pattern via a `model-cache` PVC with `HF_HOME=/models`, offline flag unset); `api` becomes a **Deployment (replicas: 1** — embedded Chroma + in-memory BM25 forbid more; PRODUCTION.md gaps #1/#2, fixed in 6b**)** whose **initContainer** waits for the index (k8s's `depends_on`); `web` serves Angular unchanged; an **Ingress** (ingress-nginx) owns routing: `/` → web, `/api(/|$)(.*)` → api with rewrite `/$2`.

**Tech Stack:** Docker Desktop Kubernetes v1.34 (context `docker-desktop`, single node, default storageclass `hostpath`/Immediate), kubectl v1.34, ingress-nginx controller (pinned manifest), Phase 5 images `rag-backend:latest` / `rag-frontend:latest`.

## Global Constraints

- **Repo root:** `C:/Users/abd/Desktop/RAG hybrid Search` (main repo, branch `main` — user consented to committing on main; never push unless asked). Windows host; run kubectl/docker from Git Bash.
- **Commit per task**; every commit message ends with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.
- **Native Write/Edit** for all files. Manifests are plain YAML under `k8s/`, numbered for apply order. No Helm/kustomize.
- **Namespace `rag`** for everything; all kubectl commands use `-n rag` (except cluster-scoped).
- **Images are local**: `imagePullPolicy: IfNotPresent` on both images; no registry.
- **`fsGroup: 1000`** (verified: image user `appuser` is uid/gid 1000) in the pod securityContext of every pod that mounts a PVC — hostpath PVCs arrive root-owned; without fsGroup the non-root app cannot write. This is load-bearing, not optional.
- **Secrets never committed**: Secret `rag-secrets` is created imperatively from `.env`; manifests and README contain only the command. If `.env` is missing, copy `.env.example` (placeholder key is fine for everything except live Groq answers).
- **api keeps the baked model** (`HF_HUB_OFFLINE: "1"`); **only the ingest Job** uses the model-cache PVC pattern (`HF_HOME=/models`, no offline flag).
- Do NOT touch `docs/vault/`. No app-code changes anywhere in this phase.

---

## File Structure (this phase)

```
k8s/
  00-namespace.yaml     # NEW: Namespace rag
  01-config.yaml        # NEW: ConfigMap rag-config (non-secret env)
  02-pvc.yaml           # NEW: PVCs chroma-data + model-cache
  03-ingest-job.yaml    # NEW: Job rag-ingest (model-cache lesson lives here)
  04-api.yaml           # NEW: Deployment rag-api + Service rag-api (initContainer, probes)
  05-web.yaml           # NEW: Deployment rag-web + Service rag-web
  06-ingress.yaml       # NEW: Ingress rag (/ → web, /api → api with rewrite)
README.md               # MODIFY: "Run on Kubernetes" section
docs/PRODUCTION.md      # MODIFY: gap #8 → 🟢 (probes); replicas:1 note on #1/#2
docs/learning/rag-tutor-brief.md  # MODIFY (Task 5): Phase 6a status
```

## Existing facts this builds on (verified — do NOT re-derive)

- Cluster live: context `docker-desktop`, node Ready, v1.34.1; only system namespaces exist. Default storageclass `hostpath`, volumeBindingMode `Immediate`.
- Host port 80 is free (checked via netstat).
- `rag-backend:latest` (2.72 GB): user `appuser` uid/gid **1000**, `WORKDIR /app`, model baked at `HF_HOME=/opt/hf-cache`, docs at `/app/docs/company`, CMD uvicorn `0.0.0.0:8000`, `/health` returns `{"status":"ok"}` (~23s to ready incl. model+BM25 load). Ingest command: `python -m rag.ingest` → writes `$CHROMA_DIR` (default `.chroma` → `/app/.chroma`), prints `Ingested 34 chunks ...`.
- `rag-frontend:latest`: nginx on :80 serving Angular; its internal `/api` proxy is unused in k8s (Ingress routes instead) — nginx only *boots* if the hostname `api` resolves? **No** — it always boots; the `proxy_pass http://api:8000/` upstream is resolved at startup, so the pod DOES need the name `api` to resolve. **Mitigation built into Task 4**: the api Service is named `api` (not `rag-api`) so in-namespace DNS satisfies nginx. (Design said "Service rag-api"; this plan names the api Service **`api`** and the web Service **`web`** for this exact reason — deviation from spec naming, same topology.)
- `.env.example` keys: GROQ_API_KEY, GROQ_MODEL=llama-3.1-8b-instant, EMBEDDING_MODEL=all-MiniLM-L6-v2, CHROMA_DIR=.chroma, DOCS_DIR=docs/company, CHUNK_SIZE=600, CHUNK_OVERLAP=100, TOP_K=4.

---

## Task 0: Spike — ingress-nginx install + controller Ready

**Goal:** De-risk the only third-party moving part before writing manifests that depend on it. No repo files committed.

**Files:** none (cluster-side only).

- [ ] **Step 1: Install ingress-nginx (pinned upstream manifest, cloud provider variant — Docker Desktop supports LoadBalancer)**

```bash
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.13.3/deploy/static/provider/cloud/deploy.yaml
```
Expected: a stream of `created` lines (namespace ingress-nginx, deployment, services, RBAC, jobs).
> If that tag 404s (version rotated), list tags at https://github.com/kubernetes/ingress-nginx/releases, pick the newest `controller-v1.x.y` supporting k8s 1.34, substitute, and record the version used in your report.

- [ ] **Step 2: Wait for the controller to be Ready**

```bash
kubectl wait --namespace ingress-nginx --for=condition=ready pod --selector=app.kubernetes.io/component=controller --timeout=180s
```
Expected: `pod/ingress-nginx-controller-... condition met`.

- [ ] **Step 3: Verify the LoadBalancer binds localhost:80**

```bash
kubectl get svc -n ingress-nginx ingress-nginx-controller
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/
```
Expected: EXTERNAL-IP `localhost`; curl returns `404` (controller's default backend — that IS success: nginx answered, no Ingress rules exist yet).

No commit (nothing in the repo changed).

---

## Task 1: Namespace, ConfigMap, PVCs

**Files:**
- Create: `k8s/00-namespace.yaml`, `k8s/01-config.yaml`, `k8s/02-pvc.yaml`

**Interfaces:**
- Produces: namespace `rag`; ConfigMap `rag-config` (envFrom'd by Tasks 2–3); PVCs `chroma-data` and `model-cache` (mounted by Tasks 2–3).

- [ ] **Step 1: Write `k8s/00-namespace.yaml`**

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: rag
```

- [ ] **Step 2: Write `k8s/01-config.yaml`** (non-secret env; mirrors `.env.example`)

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: rag-config
  namespace: rag
data:
  GROQ_MODEL: "llama-3.1-8b-instant"
  EMBEDDING_MODEL: "all-MiniLM-L6-v2"
  CHROMA_DIR: ".chroma"          # relative to WORKDIR /app -> the chroma-data PVC mount
  DOCS_DIR: "docs/company"       # baked into the image
  CHUNK_SIZE: "600"
  CHUNK_OVERLAP: "100"
  TOP_K: "4"
```

- [ ] **Step 3: Write `k8s/02-pvc.yaml`**

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: chroma-data
  namespace: rag
spec:
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: model-cache
  namespace: rag
spec:
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 2Gi
```
(No `storageClassName` — the default `hostpath` class applies; binding is Immediate on this cluster.)

- [ ] **Step 4: Apply and verify**

```bash
kubectl apply -f k8s/00-namespace.yaml -f k8s/01-config.yaml -f k8s/02-pvc.yaml
kubectl get pvc -n rag
```
Expected: both PVCs `Bound` (Immediate binding), ConfigMap created.

- [ ] **Step 5: Commit**

```bash
git add k8s/00-namespace.yaml k8s/01-config.yaml k8s/02-pvc.yaml
git commit -m "feat(k8s): namespace, config, and PVCs for the rag stack

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: Secret (imperative) + ingest Job with the model-cache lesson

**Files:**
- Create: `k8s/03-ingest-job.yaml`

**Interfaces:**
- Consumes: namespace/ConfigMap/PVCs (Task 1); `rag-backend:latest`.
- Produces: Secret `rag-secrets` (envFrom'd by Task 3's api too); a populated `chroma-data` PVC (Chroma index) and `model-cache` PVC (HF cache). Job name `rag-ingest`.

- [ ] **Step 1: Create the Secret from `.env` (imperative — never a committed manifest)**

```bash
cd "C:/Users/abd/Desktop/RAG hybrid Search"
test -f .env || cp .env.example .env   # placeholder OK for everything except live Groq answers
kubectl create secret generic rag-secrets -n rag --from-env-file=.env
kubectl get secret rag-secrets -n rag
```
Expected: `secret/rag-secrets created`; the get shows it exists (do NOT print its contents into any report).
> Note: `--from-env-file` imports every key in `.env` (including non-secrets). The api/Job take `envFrom: configMap` FIRST then `secretRef` — the Secret's copies win on key collisions, which is harmless here because the values are identical.

- [ ] **Step 2: Write `k8s/03-ingest-job.yaml`**

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: rag-ingest
  namespace: rag
spec:
  backoffLimit: 2
  template:
    metadata:
      labels:
        app: rag-ingest
    spec:
      restartPolicy: Never
      securityContext:
        fsGroup: 1000            # hostpath PVCs arrive root-owned; appuser is uid/gid 1000
      containers:
        - name: ingest
          image: rag-backend:latest
          imagePullPolicy: IfNotPresent
          command: ["python", "-m", "rag.ingest"]
          envFrom:
            - configMapRef:
                name: rag-config
            - secretRef:
                name: rag-secrets
          env:
            # THE MODEL-CACHE LESSON: unlike the api (baked model + HF_HUB_OFFLINE=1),
            # the Job downloads the model at runtime into a PVC-backed HF cache —
            # the pattern big pipelines use for models too large to bake into images.
            # First run downloads (~90 MB); re-runs hit the cache (see verification).
            - name: HF_HOME
              value: /models
          volumeMounts:
            - name: chroma-data
              mountPath: /app/.chroma
            - name: model-cache
              mountPath: /models
      volumes:
        - name: chroma-data
          persistentVolumeClaim:
            claimName: chroma-data
        - name: model-cache
          persistentVolumeClaim:
            claimName: model-cache
```

- [ ] **Step 3: Apply and verify the Job completes (first run: downloads model)**

```bash
kubectl apply -f k8s/03-ingest-job.yaml
kubectl wait -n rag --for=condition=complete job/rag-ingest --timeout=300s
kubectl logs -n rag job/rag-ingest | tail -3
```
Expected: `job.batch/rag-ingest condition met`; logs end with `Ingested 34 chunks from docs/company into .chroma`.

- [ ] **Step 4: Prove the model cache (re-run must NOT download)**

```bash
kubectl delete job rag-ingest -n rag
kubectl apply -f k8s/03-ingest-job.yaml
kubectl wait -n rag --for=condition=complete job/rag-ingest --timeout=180s
kubectl logs -n rag job/rag-ingest 2>&1 | grep -ciE "download" || echo "no download lines"
```
Expected: completes noticeably faster; `no download lines` (or 0) — the HF cache on the PVC was hit. Capture both runs' durations in the report (`kubectl get job -n rag rag-ingest -o jsonpath='{.status.completionTime}'` minus startTime, or the pod's age arithmetic — approximate is fine).

- [ ] **Step 5: Commit**

```bash
git add k8s/03-ingest-job.yaml
git commit -m "feat(k8s): ingest Job — index into chroma-data PVC, model-cache PVC lesson

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: api Deployment + Service (initContainer, probes, fsGroup)

**Files:**
- Create: `k8s/04-api.yaml`

**Interfaces:**
- Consumes: ConfigMap `rag-config`, Secret `rag-secrets`, PVC `chroma-data` (populated by Task 2).
- Produces: Deployment `rag-api`; **Service named `api`** on port 8000 (NOT `rag-api` — the web image's nginx resolves the upstream hostname `api` at startup; the Service name satisfies that DNS lookup in-namespace). Task 4's Ingress and web pod both rely on the name `api`.

- [ ] **Step 1: Write `k8s/04-api.yaml`**

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: rag-api
  namespace: rag
spec:
  replicas: 1   # embedded Chroma (single-writer file DB) + per-process BM25 forbid >1;
                # this is PRODUCTION.md gaps #1/#2 — removed in Phase 6b (Qdrant).
  selector:
    matchLabels:
      app: rag-api
  template:
    metadata:
      labels:
        app: rag-api
    spec:
      securityContext:
        fsGroup: 1000            # PVC writability for appuser (uid/gid 1000)
      initContainers:
        # k8s's answer to compose `depends_on: service_completed_successfully`:
        # hold the app container until the ingest Job has written the index.
        - name: wait-for-index
          image: busybox:1.36
          command: ["sh", "-c", "until [ -n \"$(ls -A /index 2>/dev/null)\" ]; do echo waiting for chroma index...; sleep 3; done"]
          volumeMounts:
            - name: chroma-data
              mountPath: /index
              readOnly: true
      containers:
        - name: api
          image: rag-backend:latest
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8000
          envFrom:
            - configMapRef:
                name: rag-config
            - secretRef:
                name: rag-secrets
          env:
            - name: HF_HUB_OFFLINE
              value: "1"          # model is baked into this image (Phase 5) — no HF calls
          volumeMounts:
            - name: chroma-data
              mountPath: /app/.chroma
          resources:
            requests:
              memory: "1Gi"
              cpu: "250m"
            limits:
              memory: "2Gi"
          readinessProbe:          # gates traffic until model + BM25 index are loaded (~23s)
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 5
            failureThreshold: 12   # up to ~70s grace
          livenessProbe:           # restarts a wedged process; slower cadence than readiness
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 60
            periodSeconds: 15
            failureThreshold: 3
      volumes:
        - name: chroma-data
          persistentVolumeClaim:
            claimName: chroma-data
---
apiVersion: v1
kind: Service
metadata:
  name: api           # deliberate: web's nginx resolves upstream "api" at boot
  namespace: rag
spec:
  selector:
    app: rag-api
  ports:
    - port: 8000
      targetPort: 8000
```

- [ ] **Step 2: Apply and watch it come up**

```bash
kubectl apply -f k8s/04-api.yaml
kubectl rollout status deployment/rag-api -n rag --timeout=180s
kubectl get pods -n rag -l app=rag-api
```
Expected: initContainer completes immediately (index exists), rollout `successfully rolled out`, pod `1/1 Running`.

- [ ] **Step 3: Smoke /health through the Service (cluster-internal)**

```bash
kubectl run curl-test -n rag --rm -i --restart=Never --image=curlimages/curl -- -s http://api:8000/health
```
Expected: `{"status":"ok"}` (pod auto-deletes afterwards).

- [ ] **Step 4: Commit**

```bash
git add k8s/04-api.yaml
git commit -m "feat(k8s): api Deployment (initContainer index gate, probes) + Service 'api'

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: web Deployment/Service + Ingress + full e2e

**Files:**
- Create: `k8s/05-web.yaml`, `k8s/06-ingress.yaml`

**Interfaces:**
- Consumes: Service `api` (Task 3 — web's nginx boot-resolves this name), ingress-nginx controller (Task 0).
- Produces: the browsable stack at `http://localhost/`.

- [ ] **Step 1: Write `k8s/05-web.yaml`**

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: rag-web
  namespace: rag
spec:
  replicas: 1
  selector:
    matchLabels:
      app: rag-web
  template:
    metadata:
      labels:
        app: rag-web
    spec:
      containers:
        - name: web
          image: rag-frontend:latest
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            initialDelaySeconds: 3
            periodSeconds: 5
          resources:
            requests:
              memory: "64Mi"
              cpu: "50m"
            limits:
              memory: "128Mi"
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: rag
spec:
  selector:
    app: rag-web
  ports:
    - port: 80
      targetPort: 80
```

- [ ] **Step 2: Write `k8s/06-ingress.yaml`**

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: rag
  namespace: rag
  annotations:
    # k8s twin of the compose-nginx trailing-slash strip: /api/query -> /query
    nginx.ingress.kubernetes.io/rewrite-target: /$2
spec:
  ingressClassName: nginx
  rules:
    - http:
        paths:
          - path: /api(/|$)(.*)
            pathType: ImplementationSpecific
            backend:
              service:
                name: api
                port:
                  number: 8000
          - path: /()(.*)
            pathType: ImplementationSpecific
            backend:
              service:
                name: web
                port:
                  number: 80
```
(Both paths use capture groups because `rewrite-target: /$2` applies Ingress-wide; `/()(.*)` makes `/$2` the identity for web traffic.)

- [ ] **Step 3: Apply and verify routing**

```bash
kubectl apply -f k8s/05-web.yaml -f k8s/06-ingress.yaml
kubectl rollout status deployment/rag-web -n rag --timeout=120s
curl -s http://localhost/api/health
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/
```
Expected: `{"status":"ok"}` from the first curl (Ingress → api with rewrite); `200` from the second (Angular index.html via web).

- [ ] **Step 4: e2e query through the Ingress**

```bash
curl -s -X POST http://localhost/api/query -H 'content-type: application/json' -d '{"question":"How many vacation days do employees get?"}' | head -c 400
```
Expected — depends on the key in the Secret:
- Real GROQ key: JSON with a non-empty `"answer"`, `"sources"`, timing fields.
- Placeholder key: a 500/error payload whose api log (`kubectl logs -n rag deploy/rag-api | tail -5`) shows the request reached `/query` and failed at Groq auth — the routing chain is proven either way. Capture which case occurred.

- [ ] **Step 5: Self-healing demo (the "why Kubernetes" moment)**

```bash
kubectl delete pod -n rag -l app=rag-api
kubectl get pods -n rag -l app=rag-api -w &
sleep 45 && kill %1
curl -s http://localhost/api/health
```
Expected: old pod Terminating, new pod created automatically, initContainer instant (index exists), readiness holds Service traffic until model loads, then `{"status":"ok"}` again. Capture the pod transition in the report.

- [ ] **Step 6: Commit**

```bash
git add k8s/05-web.yaml k8s/06-ingress.yaml
git commit -m "feat(k8s): web Deployment/Service + Ingress routing (/ and /api rewrite)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Docs — README k8s section, PRODUCTION.md, tutor brief, memory

**Files:**
- Modify: `README.md` (add "Run on Kubernetes" after the Docker section)
- Modify: `docs/PRODUCTION.md` (gap #8 → 🟢; replicas:1 note under #1/#2 if not already implied)
- Modify: `docs/learning/rag-tutor-brief.md` (Phase 6a status entry)
- Modify: `C:\Users\abd\.claude\projects\C--Users-abd-Desktop-RAG-hybrid-Search\memory\rag-project-state.md` (6a ✅, 6b next, key commands)

- [ ] **Step 1: README section** (insert after the "Run with Docker (Phase 5)" section)

```markdown
## Run on Kubernetes (Phase 6a)

Prerequisites: Docker Desktop with Kubernetes enabled (context `docker-desktop`),
the Phase 5 images built locally (`docker compose build`), and a `.env`.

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

- The ingest **Job** writes the Chroma index to the `chroma-data` PVC and demonstrates
  the runtime **model-cache pattern** (`HF_HOME` on a PVC — re-runs skip the download).
  The api keeps the baked model — both patterns side by side.
- `rag-api` runs **replicas: 1** by design: embedded Chroma + in-memory BM25 (see
  `docs/PRODUCTION.md` #1/#2). Phase 6b (Qdrant) lifts this.
- Re-ingest: `kubectl delete job rag-ingest -n rag && kubectl apply -f k8s/03-ingest-job.yaml`.
- Teardown: `kubectl delete ns rag` (add the ingress-nginx namespace to remove the controller).
```
(If the Task 0 spike pinned a different ingress-nginx version, use that URL here.)
Note: `kubectl apply -f k8s/` applies the Job alongside everything else on first run —
the api's initContainer absorbs the ordering, that's the point of it.

- [ ] **Step 2: PRODUCTION.md** — change section 8 header/body:

From:
```markdown
## 8. Cold start / readiness — 🟡 → Phase 6
```
To:
```markdown
## 8. Cold start / readiness — 🟢 done (Phase 6a)
```
and replace the section body's mitigation sentence with:
```markdown
**Now (delivered in Phase 6a):** Kubernetes readiness probe on `/health` gates traffic
until the model and BM25 index are loaded (liveness probe restarts a wedged process);
an initContainer holds the api until the ingest Job has produced the index.
```
and in the summary table change `| 8 | Cold start / readiness | 🟡 | Phase 6 (probes) |`
to `| 8 | Cold start / readiness | 🟢 | Phase 6a (probes, done) |`.

- [ ] **Step 3: Tutor brief** — replace the `▶️ Phase 6 (next)` line with a `✅ Phase 6a DONE` entry (k8s objects learned: Namespace, ConfigMap/Secret, PVC + fsGroup trap, Job, initContainer, Deployment, Service, Ingress + rewrite, readiness vs liveness; model-cache PVC vs baked image, side by side; replicas:1 constraint and why) and a `▶️ Phase 6b (next): Qdrant swap` line.

- [ ] **Step 4: Memory file** — in `rag-project-state.md`: mark 6a ✅ under Status (one bullet: what runs where + the Service-named-`api` nginx-boot gotcha + fsGroup:1000 gotcha), set 6b as the head of next steps, add key commands (`kubectl apply -f k8s/`, secret creation, re-ingest, teardown).

- [ ] **Step 5: Commit**

```bash
git add README.md docs/PRODUCTION.md docs/learning/rag-tutor-brief.md
git commit -m "docs: Phase 6a (Kubernetes) complete — run instructions, gap #8 closed

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review (author checklist — completed)

**Spec coverage:** namespace+YAML layout (T1) ✓; ConfigMap/imperative Secret (T1/T2) ✓; PVCs (T1) ✓; ingest Job + model-cache lesson + re-run proof (T2) ✓; api Deployment replicas:1 + initContainer + probes + baked model (T3) ✓; web unchanged (T4) ✓; ingress-nginx install + Ingress with rewrite (T0/T4) ✓; e2e + self-healing demo (T4) ✓; README/PRODUCTION #8/tutor/memory (T5) ✓; pytest re-run not needed (zero app-code changes; spec's item 7 covered by "no changes" — checked: no task touches rag/ or frontend/src).

**Deviation from spec (deliberate, documented in T3):** Services named `api`/`web` instead of `rag-api`/`rag-web` — the web image's nginx resolves upstream `api` at boot; naming the Service `api` lets the image run truly unchanged. Deployments keep `rag-` names.

**Placeholder scan:** none; all manifests complete; all commands have expected output.

**Consistency:** Service name `api` used in initContainer-adjacent docs, Ingress backend, curl smoke (T3 S3), README; `fsGroup: 1000` on both PVC-mounting pods; `HF_HOME=/models` only in the Job; ConfigMap keys match `.env.example` and `rag/config.py` env names. ✓
