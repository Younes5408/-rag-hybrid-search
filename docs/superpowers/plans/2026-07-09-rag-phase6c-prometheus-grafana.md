# RAG Phase 6c — Prometheus + Grafana Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up Prometheus + Grafana in-cluster (plain YAML, `rag` namespace) so the app's existing `/metrics` endpoint is scraped per-pod and visualised on a provisioned-as-code RAG dashboard reachable at `http://localhost/grafana`.

**Architecture:** Prometheus (Deployment + Service) uses a `ServiceAccount` + read-only `ClusterRole` on `pods` to discover the two annotated `rag-api` pods via `kubernetes_sd_configs role=pod`, scraping each `:8000/metrics` every 15s. Grafana (Deployment + Service) loads its datasource, dashboard-provider, and the RAG dashboard JSON from ConfigMaps at boot. Both are reachable through a **second, no-rewrite** Ingress resource on the existing `localhost` host. Zero Python changes.

**Tech Stack:** Kubernetes (Docker Desktop), ingress-nginx v1.13.3, `prom/prometheus`, `grafana/grafana`, plain YAML manifests (no Helm), PromQL, Grafana dashboards-as-code.

## Global Constraints

- **Zero application-code changes.** No edits to any file under `rag/`, no test changes, no compose changes, no frontend changes, no Qdrant manifest changes. Monitoring is k8s-only this phase.
- **Plain YAML only** — hand-rolled manifests, read every line. No Helm / `kube-prometheus-stack` (documented as the honest production gap, not installed).
- **Same `rag` namespace** for all monitoring pieces (production uses a separate `monitoring` namespace — noted in docs, not done here).
- **Pin every image tag** — no `:latest` for `prom/prometheus` or `grafana/grafana`. Use `prom/prometheus:v2.53.0` and `grafana/grafana:11.1.0`.
- **`imagePullPolicy: IfNotPresent`** on both (Docker Desktop shares the local image store; matches the repo convention in `07-qdrant.yaml`).
- **Scrape gating is annotation-based**, never hard-coded pod IPs: `prometheus.io/scrape: "true"`, `prometheus.io/port: "8000"`, `prometheus.io/path: "/metrics"`. Relabel rules map annotations → target, so any future annotated pod is scraped with zero Prometheus config change.
- **Least privilege:** the Prometheus ClusterRole is `pods` only, verbs `get`/`list`/`watch`.
- **Sub-path awareness is mandatory** (classic gotcha): Grafana needs `GF_SERVER_ROOT_URL=http://localhost/grafana` + `GF_SERVER_SERVE_FROM_SUB_PATH=true`; Prometheus needs `--web.external-url=http://localhost/prometheus`. The monitoring Ingress carries **no** `rewrite-target` annotation — the apps are sub-path-aware themselves and must NOT be rewritten.
- **Grafana metric names (verbatim, from `rag/metrics.py` + instrumentator):** `rag_queries_total`, `rag_refusals_total`, `rag_retrieval_seconds_bucket`, `rag_generation_seconds_bucket`, `http_request_duration_seconds_count`, `http_request_duration_seconds_bucket`, `up`.
- **Provisioned datasource uid = `prometheus`** — the dashboard JSON references this fixed uid so provisioning is deterministic (no auto-generated uid mismatch).

---

## File Structure

| Path | Change | Responsibility |
|---|---|---|
| `k8s/04-api.yaml` | MODIFY | Add three `prometheus.io/*` annotations to the api pod template metadata. Nothing else. |
| `k8s/08-prometheus.yaml` | NEW | ServiceAccount + ClusterRole + ClusterRoleBinding; `prometheus-config` ConfigMap (`prometheus.yml`); Deployment (emptyDir, sub-path arg); Service `prometheus:9090`. |
| `k8s/09-grafana.yaml` | NEW | `grafana-datasources` + `grafana-dashboard-provider` ConfigMaps; Deployment (sub-path env, anon admin); Service `grafana:3000`. |
| `k8s/09-grafana-dashboard.yaml` | NEW | `grafana-dashboard-rag` ConfigMap holding `rag-dashboard.json` (the big reviewable artifact). |
| `k8s/06-ingress.yaml` | MODIFY | Append a second Ingress `rag-monitoring` (`---`-separated) with `/grafana` and `/prometheus` Prefix paths, **no annotations**. |
| `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md` | MODIFY | Monitoring section (URLs, dashboard contents, re-apply steps); PRODUCTION #7 update; tutor-brief `✅ Phase 6c DONE`. |

**Execution note (worktree):** Work happens in the existing worktree `happy-ramanujan-bf39f1` on branch `claude/stoic-chebyshev-849a6f` (already at spec commit `b7a00b0`). The k8s cluster is Docker Desktop; the `rag` stack from Phases 6a/6b must be running (`kubectl get pods -n rag` shows `rag-api` ×2, `qdrant`, `rag-web` Ready). Intermediate verification before the Ingress task uses `kubectl port-forward`.

---

### Task 1: Annotate the api pods for scraping

The smallest enabling change: without these annotations Prometheus discovers the pods but the `keep` relabel drops them, so this must land first.

**Files:**
- Modify: `k8s/04-api.yaml` (pod template metadata, around line 12-15)

**Interfaces:**
- Produces: two `rag-api` pods carrying `prometheus.io/scrape="true"`, `prometheus.io/port="8000"`, `prometheus.io/path="/metrics"` on their pod metadata — consumed by Task 2's relabel rules.

- [ ] **Step 1: Edit the pod template metadata**

In `k8s/04-api.yaml`, change the pod template block:

```yaml
  template:
    metadata:
      labels:
        app: rag-api
```

to:

```yaml
  template:
    metadata:
      labels:
        app: rag-api
      annotations:
        # Phase 6c: annotation-gated Prometheus pod discovery. Relabeling in
        # 08-prometheus.yaml maps these to the scrape target — no hard-coded IPs,
        # and any future annotated pod is scraped with zero Prometheus config change.
        prometheus.io/scrape: "true"
        prometheus.io/port: "8000"
        prometheus.io/path: "/metrics"
```

- [ ] **Step 2: Apply and force a rollout**

Run:
```bash
kubectl apply -f k8s/04-api.yaml
kubectl rollout status deployment/rag-api -n rag --timeout=120s
```
Expected: `deployment "rag-api" successfully rolled out`.

- [ ] **Step 3: Verify the annotations landed on BOTH pods**

Run:
```bash
kubectl get pods -n rag -l app=rag-api -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.metadata.annotations.prometheus\.io/scrape}{"\n"}{end}'
```
Expected: two lines, each ending in `true`. (If only one shows, the old ReplicaSet lingered — re-check `kubectl rollout status`.)

- [ ] **Step 4: Commit**

```bash
git add k8s/04-api.yaml
git commit -m "feat(k8s): annotate rag-api pods for Prometheus scrape discovery"
```

---

### Task 2: Prometheus (RBAC + config + deployment + service)

**Files:**
- Create: `k8s/08-prometheus.yaml`

**Interfaces:**
- Consumes: the pod annotations from Task 1.
- Produces: Service `prometheus:9090` (queried by Grafana's datasource in Task 3); a scrape job `rag-pods` exposing `up{job="rag-pods"}` and all `rag_*` / `http_*` series (consumed by the dashboard in Task 4).

- [ ] **Step 1: Write the manifest**

Create `k8s/08-prometheus.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: prometheus
  namespace: rag
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: prometheus
rules:
  # Least privilege for a scraper: read-only, pods only. Endpoints/services/nodes
  # are NOT needed because discovery is role=pod scoped to the rag namespace.
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: prometheus
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: prometheus
subjects:
  - kind: ServiceAccount
    name: prometheus
    namespace: rag
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: prometheus-config
  namespace: rag
data:
  prometheus.yml: |
    global:
      scrape_interval: 15s
    scrape_configs:
      - job_name: rag-pods
        kubernetes_sd_configs:
          - role: pod
            namespaces:
              names: [rag]
        relabel_configs:
          # keep only pods that opted in via annotation
          - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_scrape]
            action: keep
            regex: "true"
          # annotation -> metrics path
          - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_path]
            action: replace
            target_label: __metrics_path__
            regex: (.+)
          # annotation port -> host:port target address
          - source_labels: [__address__, __meta_kubernetes_pod_annotation_prometheus_io_port]
            action: replace
            regex: ([^:]+)(?::\d+)?;(\d+)
            replacement: $1:$2
            target_label: __address__
          # helpful labels for PromQL grouping (per-pod panels)
          - source_labels: [__meta_kubernetes_pod_name]
            target_label: pod
          - source_labels: [__meta_kubernetes_namespace]
            target_label: namespace
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: prometheus
  namespace: rag
spec:
  replicas: 1
  selector:
    matchLabels:
      app: prometheus
  template:
    metadata:
      labels:
        app: prometheus
    spec:
      serviceAccountName: prometheus
      containers:
        - name: prometheus
          image: prom/prometheus:v2.53.0
          imagePullPolicy: IfNotPresent
          args:
            - --config.file=/etc/prometheus/prometheus.yml
            - --storage.tsdb.path=/prometheus
            # sub-path serving behind the Ingress /prometheus path (no rewrite)
            - --web.external-url=http://localhost/prometheus
          ports:
            - containerPort: 9090
          volumeMounts:
            - name: config
              mountPath: /etc/prometheus
            - name: data
              mountPath: /prometheus
          readinessProbe:
            httpGet: { path: /prometheus/-/ready, port: 9090 }
            initialDelaySeconds: 5
            periodSeconds: 5
      volumes:
        - name: config
          configMap:
            name: prometheus-config
        - name: data
          emptyDir: {}   # ephemeral by design; a restart wipes history (documented)
---
apiVersion: v1
kind: Service
metadata:
  name: prometheus
  namespace: rag
spec:
  selector:
    app: prometheus
  ports:
    - port: 9090
      targetPort: 9090
```

- [ ] **Step 2: Apply and wait for Ready**

Run:
```bash
kubectl apply -f k8s/08-prometheus.yaml
kubectl rollout status deployment/prometheus -n rag --timeout=120s
```
Expected: `deployment "prometheus" successfully rolled out`. (If it crash-loops, `kubectl logs deploy/prometheus -n rag` shows a `prometheus.yml` parse error — the config is one job, so the error is localised.)

- [ ] **Step 3: Verify 2 targets UP via port-forward**

Run (background the port-forward, query, then kill it):
```bash
kubectl port-forward -n rag svc/prometheus 9090:9090 &
sleep 3
curl -s 'http://localhost:9090/prometheus/api/v1/query?query=up{job="rag-pods"}' | grep -o '"value"' | wc -l
kill %1
```
Expected: `2` (two UP targets — one per api pod). If `0`, the annotations from Task 1 didn't land or the relabel `keep` dropped everything — re-check Task 1 Step 3.

- [ ] **Step 4: Commit**

```bash
git add k8s/08-prometheus.yaml
git commit -m "feat(k8s): Prometheus — RBAC pod discovery, annotation relabeling, per-pod scrape"
```

---

### Task 3: Grafana (datasource + provider + deployment + service)

Stands Grafana up with the Prometheus datasource provisioned, but **no dashboard yet** (that's Task 4 — keeps the dashboard JSON as its own reviewable commit).

**Files:**
- Create: `k8s/09-grafana.yaml`

**Interfaces:**
- Consumes: Service `prometheus:9090` from Task 2.
- Produces: Service `grafana:3000`; a running Grafana with datasource uid `prometheus` and a file-provider watching `/var/lib/grafana/dashboards` (Task 4 drops the dashboard JSON there).

- [ ] **Step 1: Write the manifest**

Create `k8s/09-grafana.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-datasources
  namespace: rag
data:
  datasources.yaml: |
    apiVersion: 1
    datasources:
      - name: Prometheus
        type: prometheus
        uid: prometheus          # fixed uid so the provisioned dashboard binds deterministically
        access: proxy
        url: http://prometheus:9090
        isDefault: true
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-dashboard-provider
  namespace: rag
data:
  provider.yaml: |
    apiVersion: 1
    providers:
      - name: rag
        orgId: 1
        folder: ''
        type: file
        disableDeletion: false
        editable: true
        options:
          path: /var/lib/grafana/dashboards
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: grafana
  namespace: rag
spec:
  replicas: 1
  selector:
    matchLabels:
      app: grafana
  template:
    metadata:
      labels:
        app: grafana
    spec:
      containers:
        - name: grafana
          image: grafana/grafana:11.1.0
          imagePullPolicy: IfNotPresent
          env:
            # sub-path serving behind the Ingress /grafana path (no rewrite)
            - name: GF_SERVER_ROOT_URL
              value: http://localhost/grafana
            - name: GF_SERVER_SERVE_FROM_SUB_PATH
              value: "true"
            # local-only convenience — anonymous admin. NEVER in production.
            - name: GF_AUTH_ANONYMOUS_ENABLED
              value: "true"
            - name: GF_AUTH_ANONYMOUS_ORG_ROLE
              value: Admin
          ports:
            - containerPort: 3000
          volumeMounts:
            - name: datasources
              mountPath: /etc/grafana/provisioning/datasources
            - name: dashboard-provider
              mountPath: /etc/grafana/provisioning/dashboards
            - name: dashboards
              mountPath: /var/lib/grafana/dashboards
          readinessProbe:
            httpGet: { path: /grafana/api/health, port: 3000 }
            initialDelaySeconds: 10
            periodSeconds: 5
      volumes:
        - name: datasources
          configMap:
            name: grafana-datasources
        - name: dashboard-provider
          configMap:
            name: grafana-dashboard-provider
        - name: dashboards
          configMap:
            name: grafana-dashboard-rag   # created in Task 4; apply order handles it
            optional: true                 # lets Grafana start before Task 4 lands
---
apiVersion: v1
kind: Service
metadata:
  name: grafana
  namespace: rag
spec:
  selector:
    app: grafana
  ports:
    - port: 3000
      targetPort: 3000
```

- [ ] **Step 2: Apply and wait for Ready**

Run:
```bash
kubectl apply -f k8s/09-grafana.yaml
kubectl rollout status deployment/grafana -n rag --timeout=120s
```
Expected: `deployment "grafana" successfully rolled out`.

- [ ] **Step 3: Verify the datasource provisioned via port-forward**

Run:
```bash
kubectl port-forward -n rag svc/grafana 3000:3000 &
sleep 3
curl -s http://localhost:3000/grafana/api/health | grep -o '"database": *"ok"'
curl -s http://localhost:3000/grafana/api/datasources | grep -o '"uid":"prometheus"'
kill %1
```
Expected: `"database": "ok"` and `"uid":"prometheus"` both print. (The `optional: true` dashboards volume means the missing `grafana-dashboard-rag` ConfigMap does not block startup.)

- [ ] **Step 4: Commit**

```bash
git add k8s/09-grafana.yaml
git commit -m "feat(k8s): Grafana — provisioned Prometheus datasource, sub-path serving, anon admin"
```

---

### Task 4: RAG dashboard JSON (provisioned)

The big reviewable artifact — six panels bound to the `prometheus` datasource uid.

**Files:**
- Create: `k8s/09-grafana-dashboard.yaml`

**Interfaces:**
- Consumes: datasource uid `prometheus` (Task 3); the `rag_*` / `http_*` / `up` series (Task 2).
- Produces: a `grafana-dashboard-rag` ConfigMap; the running Grafana (Task 3) mounts it at `/var/lib/grafana/dashboards` and the file provider auto-loads it.

- [ ] **Step 1: Write the dashboard ConfigMap**

Create `k8s/09-grafana-dashboard.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-dashboard-rag
  namespace: rag
data:
  rag-dashboard.json: |
    {
      "uid": "rag-overview",
      "title": "RAG Overview",
      "tags": ["rag"],
      "timezone": "browser",
      "schemaVersion": 39,
      "version": 1,
      "refresh": "10s",
      "time": { "from": "now-30m", "to": "now" },
      "panels": [
        {
          "id": 1,
          "type": "timeseries",
          "title": "Query rate (total + per pod)",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 0, "y": 0 },
          "fieldConfig": { "defaults": { "unit": "reqps" }, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "sum(rate(rag_queries_total[5m]))", "legendFormat": "total" },
            { "refId": "B", "expr": "rate(rag_queries_total[5m])", "legendFormat": "{{pod}}" }
          ]
        },
        {
          "id": 2,
          "type": "timeseries",
          "title": "Refusal rate %",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 12, "y": 0 },
          "fieldConfig": { "defaults": { "unit": "percent", "min": 0, "max": 100 }, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "100 * sum(rate(rag_refusals_total[5m])) / sum(rate(rag_queries_total[5m]))", "legendFormat": "refusal %" }
          ]
        },
        {
          "id": 3,
          "type": "timeseries",
          "title": "Retrieval latency (p50 / p95)",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 0, "y": 8 },
          "fieldConfig": { "defaults": { "unit": "s" }, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "histogram_quantile(0.50, sum(rate(rag_retrieval_seconds_bucket[5m])) by (le))", "legendFormat": "p50" },
            { "refId": "B", "expr": "histogram_quantile(0.95, sum(rate(rag_retrieval_seconds_bucket[5m])) by (le))", "legendFormat": "p95" }
          ]
        },
        {
          "id": 4,
          "type": "timeseries",
          "title": "Generation latency (p50 / p95)",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 12, "y": 8 },
          "fieldConfig": { "defaults": { "unit": "s" }, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "histogram_quantile(0.50, sum(rate(rag_generation_seconds_bucket[5m])) by (le))", "legendFormat": "p50" },
            { "refId": "B", "expr": "histogram_quantile(0.95, sum(rate(rag_generation_seconds_bucket[5m])) by (le))", "legendFormat": "p95" }
          ]
        },
        {
          "id": 5,
          "type": "timeseries",
          "title": "HTTP overview (req rate + p95 duration)",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 0, "y": 16 },
          "fieldConfig": { "defaults": {}, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "sum(rate(http_request_duration_seconds_count[5m]))", "legendFormat": "req/s" },
            { "refId": "B", "expr": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))", "legendFormat": "p95 s" }
          ]
        },
        {
          "id": 6,
          "type": "stat",
          "title": "Targets UP",
          "datasource": { "type": "prometheus", "uid": "prometheus" },
          "gridPos": { "h": 8, "w": 12, "x": 12, "y": 16 },
          "fieldConfig": { "defaults": { "unit": "short", "thresholds": { "mode": "absolute", "steps": [ { "color": "red", "value": null }, { "color": "green", "value": 2 } ] } }, "overrides": [] },
          "targets": [
            { "refId": "A", "expr": "sum(up{job=\"rag-pods\"})", "legendFormat": "up" }
          ]
        }
      ]
    }
```

- [ ] **Step 2: Apply and restart Grafana to mount the new ConfigMap**

The `dashboards` volume references `grafana-dashboard-rag`; Grafana must restart to pick up the now-present ConfigMap.

Run:
```bash
kubectl apply -f k8s/09-grafana-dashboard.yaml
kubectl rollout restart deployment/grafana -n rag
kubectl rollout status deployment/grafana -n rag --timeout=120s
```
Expected: `deployment "grafana" successfully rolled out`.

- [ ] **Step 3: Verify the dashboard loaded via port-forward**

Run:
```bash
kubectl port-forward -n rag svc/grafana 3000:3000 &
sleep 3
curl -s 'http://localhost:3000/grafana/api/search?query=RAG%20Overview' | grep -o '"uid":"rag-overview"'
kill %1
```
Expected: `"uid":"rag-overview"` prints (the file provider loaded the dashboard). If empty, `kubectl logs deploy/grafana -n rag | grep -i dashboard` shows a provisioning/JSON parse error.

- [ ] **Step 4: Commit**

```bash
git add k8s/09-grafana-dashboard.yaml
git commit -m "feat(k8s): provisioned RAG Grafana dashboard (6 panels, per-pod query rate, latency quantiles)"
```

---

### Task 5: Ingress paths + end-to-end runtime verification

**Files:**
- Modify: `k8s/06-ingress.yaml` (append a second Ingress resource)

**Interfaces:**
- Consumes: Services `grafana:3000` (Task 3) and `prometheus:9090` (Task 2).
- Produces: `http://localhost/grafana` and `http://localhost/prometheus` reachable through the existing ingress-nginx.

- [ ] **Step 1: Append the monitoring Ingress**

Add to the END of `k8s/06-ingress.yaml` (after the existing `rag` Ingress, `---`-separated):

```yaml
---
# Phase 6c: monitoring paths. SEPARATE Ingress on purpose — the "rag" Ingress above
# carries rewrite-target: /$2, and ingress-nginx annotations apply to EVERY path in
# their Ingress. Grafana/Prometheus are sub-path-aware via their own flags
# (GF_SERVER_SERVE_FROM_SUB_PATH / --web.external-url) and must NOT be rewritten.
# ingress-nginx merges rules across Ingress resources on the same host.
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: rag-monitoring
  namespace: rag
spec:
  ingressClassName: nginx
  rules:
    - http:
        paths:
          - path: /grafana
            pathType: Prefix
            backend:
              service:
                name: grafana
                port:
                  number: 3000
          - path: /prometheus
            pathType: Prefix
            backend:
              service:
                name: prometheus
                port:
                  number: 9090
```

- [ ] **Step 2: Apply**

Run:
```bash
kubectl apply -f k8s/06-ingress.yaml
kubectl get ingress -n rag
```
Expected: both `rag` and `rag-monitoring` Ingresses listed on the same host.

- [ ] **Step 3: Verify both UIs reachable through the Ingress**

Run:
```bash
curl -s -o /dev/null -w "prometheus %{http_code}\n" http://localhost/prometheus/-/ready
curl -s -o /dev/null -w "grafana %{http_code}\n" http://localhost/grafana/api/health
```
Expected: `prometheus 200` and `grafana 200`.

- [ ] **Step 4: Verify Prometheus sees 2 UP targets through the Ingress**

Run:
```bash
curl -s 'http://localhost/prometheus/api/v1/query?query=up{job="rag-pods"}' | grep -o '"value"' | wc -l
```
Expected: `2`.

- [ ] **Step 5: Generate load incl. a refusal, then confirm metrics climb**

Fire ~10 in-corpus queries and one out-of-corpus (refusal) query:
```bash
for i in $(seq 1 10); do curl -s -X POST http://localhost/api/query -H 'Content-Type: application/json' -d '{"question":"How many days of PTO do I get?"}' > /dev/null; done
curl -s -X POST http://localhost/api/query -H 'Content-Type: application/json' -d '{"question":"What is the airspeed velocity of an unladen swallow?"}' > /dev/null
curl -s 'http://localhost/prometheus/api/v1/query?query=sum(rag_queries_total)' | grep -o '"value":\[[^]]*\]'
curl -s 'http://localhost/prometheus/api/v1/query?query=sum(rag_refusals_total)' | grep -o '"value":\[[^]]*\]'
```
Expected: `sum(rag_queries_total)` ≥ 11 and `sum(rag_refusals_total)` ≥ 1. (Summed across both pods — the per-process counters aggregate in PromQL; this is the core Phase 6c lesson.)

- [ ] **Step 6: Confirm the dashboard renders live (manual, browser)**

Open `http://localhost/grafana` → **Dashboards → RAG Overview**. Confirm without any manual setup:
- **Query rate** shows a `total` series plus a per-pod split (load balanced across the 2 replicas).
- **Refusal rate %** is non-zero after Step 5.
- **Retrieval** / **Generation latency** show non-zero p95.
- **Targets UP** stat reads **2** (green).

- [ ] **Step 7: Confirm the backend suite is untouched**

Run (from repo root, using the main repo's venv python — worktrees have no `.venv`):
```bash
pytest -q
```
Expected: `80 passed, 2 skipped` (unchanged — no app code touched).

- [ ] **Step 8: Commit**

```bash
git add k8s/06-ingress.yaml
git commit -m "feat(k8s): monitoring Ingress — /grafana + /prometheus (separate, no rewrite)"
```

---

### Task 6: Docs + memory close-out

**Files:**
- Modify: `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md`

**Interfaces:**
- Consumes: the working stack from Tasks 1-5.
- Produces: documentation reflecting Phase 6c; no code impact.

- [ ] **Step 1: README — add a Monitoring section**

Under the k8s run instructions, add a "Monitoring (Phase 6c)" subsection covering: the two URLs (`http://localhost/grafana`, `http://localhost/prometheus`); that `kubectl apply -f k8s/` brings it all up; the dashboard is provisioned-as-code (no clicking); Prometheus storage is `emptyDir` (restart wipes history); Grafana is anonymous-admin (local only). Match the existing README heading style and terseness.

- [ ] **Step 2: PRODUCTION.md — update gap #7**

Update the monitoring/observability gap (#7): mark Grafana+Prometheus **stood up in-cluster**; the remaining production gap is now = separate `monitoring` namespace + `kube-prometheus-stack` (Helm) + Prometheus PVC retention + real Grafana auth + Alertmanager/alert rules + Qdrant `/metrics` + node/kube-state metrics. Keep the file's existing 🟢/🟡/🔴 convention.

- [ ] **Step 3: tutor-brief — add the DONE line**

Add a `✅ Phase 6c DONE — Prometheus + Grafana in-cluster (per-pod scrape, dashboards-as-code)` line matching the existing phase-status lines.

- [ ] **Step 4: Commit**

```bash
git add README.md docs/PRODUCTION.md docs/learning/rag-tutor-brief.md
git commit -m "docs: Phase 6c complete — Prometheus + Grafana, PRODUCTION #7 updated"
```

- [ ] **Step 5: Update harness memory (after user confirms merge/close-out)**

Update `rag-project-state.md` and `MEMORY.md`: Phase 6c DONE; next = Phase 7 (auth), plus the 6b follow-on (Qdrant client timeout/retry). This is a plan step, not a commit — done via the memory tools at session close.

---

## Self-Review

**1. Spec coverage:**
- Prometheus per-pod scrape via annotation discovery + RBAC → Task 2 (+ Task 1 annotations). ✓
- Grafana provisioned datasource + dashboard-as-code → Tasks 3 + 4. ✓
- Ingress `/grafana` + `/prometheus`, separate no-rewrite Ingress → Task 5. ✓
- `04-api.yaml` annotations → Task 1. ✓
- All six dashboard panels (query rate, refusal %, retrieval latency, generation latency, HTTP overview, target health) → Task 4 JSON. ✓
- Sub-path flags (Grafana env pair + Prometheus `--web.external-url`) → Tasks 2 & 3. ✓
- emptyDir storage, anon admin, same namespace → Tasks 2 & 3. ✓
- Runtime verification (2 targets UP, load + refusal, dashboard renders, `pytest` 80/2) → Task 5. ✓
- Docs (README, PRODUCTION #7, tutor-brief, memory) → Task 6. ✓
- Zero Python/test/compose/frontend/Qdrant changes → Global Constraints, enforced by file list. ✓

**2. Placeholder scan:** No TBD/TODO. Every manifest is complete YAML; the dashboard JSON is complete. Doc steps (Task 6) describe content to write against existing files' conventions rather than inlining prose — acceptable as they modify prose docs, not code.

**3. Type/name consistency:** datasource uid `prometheus` is defined in Task 3 and referenced by every panel in Task 4. Service names `prometheus:9090` / `grafana:3000` and job name `rag-pods` are consistent across Tasks 2, 3, 4, 5. Metric names match `rag/metrics.py` verbatim (`rag_queries_total`, `rag_refusals_total`, `rag_retrieval_seconds_bucket`, `rag_generation_seconds_bucket`) and the instrumentator (`http_request_duration_seconds_*`, `up`). Annotation keys identical across Task 1 (source) and Task 2 relabel rules.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-09-rag-phase6c-prometheus-grafana.md`.
