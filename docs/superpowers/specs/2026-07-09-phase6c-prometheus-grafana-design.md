# RAG Phase 6c — Prometheus + Grafana (Design)

**Status:** approved (brainstorm complete, 2026-07-09).

**Goal:** Stand up **Prometheus + Grafana in-cluster** (plain YAML, `rag` namespace) so the
metrics the app has exposed since Phase 4 (`/metrics` on :8000) become visible: Prometheus
discovers and scrapes **both** `rag-api` pods individually via annotation-gated pod
discovery; Grafana ships a **provisioned-as-code** RAG dashboard (datasource + dashboard
JSON as ConfigMaps) reachable at `http://localhost/grafana`. **Zero Python changes.**

**Why:** Phase 6 decomposition (locked in 6a): 6a stack-on-k8s → 6b Qdrant swap → **6c
Prometheus+Grafana**. Phase 4 built the instrumentation (`rag/metrics.py`: counters +
histograms, JSON logs, per-stage timing) but nothing scrapes it. 6b made the api
`replicas: 2`, which creates the core lesson of 6c: **counters are per-process**, so
Prometheus must scrape each pod and PromQL aggregates across replicas. Learning payoff:
kubernetes service discovery + relabeling, RBAC for a scraper, PromQL
(`rate`, `histogram_quantile`), and dashboards-as-code.

## Decisions (locked during brainstorming)

1. **Scope: core only.** Prometheus scraping the api pods + one provisioned Grafana
   dashboard. Explicitly OUT: Alertmanager/alert rules, Qdrant `/metrics` scraping,
   node-exporter/kube-state-metrics, Helm. Each can be a later increment.
2. **Install: hand-rolled plain YAML (Option A)** — consistent with 6a's locked
   learning-first convention (read every manifest; no Helm). The production-standard
   `kube-prometheus-stack` Helm chart is documented as the honest gap, not installed.
3. **Grafana provisioned as code:** datasource, dashboard provider, and the RAG dashboard
   JSON live as ConfigMaps in `k8s/` — `kubectl apply` yields a working dashboard with
   zero clicking; the dashboard is a reviewable git artifact. Users still explore/edit in
   the UI on top.
4. **Access via the existing Ingress:** new paths `/grafana` and `/prometheus` on
   `http://localhost/`. Requires the sub-path flags (Grafana `GF_SERVER_ROOT_URL` +
   `serve_from_sub_path`; Prometheus `--web.external-url`) — a known gotcha, handled in
   the manifests.
5. **Same `rag` namespace** for the monitoring pieces. Production uses a separate
   `monitoring` namespace; noted in docs as the production pattern, skipped here to keep
   the moving parts minimal.
6. **Prometheus storage: `emptyDir`** — metrics are ephemeral by design in this learning
   stack (a restart wipes history); documented. A PVC is the obvious later upgrade and
   the pattern was already learned in 6a/6b.
7. **Grafana auth: anonymous admin** (`GF_AUTH_ANONYMOUS_ENABLED=true`, org role Admin) —
   local-only convenience, explicitly documented as never-in-production.

## Architecture

```
Grafana (Deployment + Svc grafana:3000) ──queries──▶ Prometheus (Deployment + Svc prometheus:9090)
   ▲  provisioning ConfigMaps:                            │ ServiceAccount + ClusterRole (pods: get/list/watch)
   │   - datasource (http://prometheus:9090)              │ prometheus.yml: kubernetes_sd_configs role=pod,
   │   - dashboard provider                               │   namespace rag, relabeling keeps only pods with
   │   - RAG dashboard JSON                               │   prometheus.io/scrape="true"
   │                                                      ▼
 browser ── http://localhost/grafana              scrapes rag-api pod A :8000/metrics
            http://localhost/prometheus           scrapes rag-api pod B :8000/metrics   (per-pod!)
            (existing Ingress "rag", 2 new paths)
```

Scrape gating is **annotation-based** on the api pod template:
`prometheus.io/scrape: "true"`, `prometheus.io/port: "8000"`, `prometheus.io/path: "/metrics"`.
Relabel rules map those annotations to the target address/path, so any future pod that adds
the annotations is scraped with zero Prometheus config changes.

## Components (files)

| Path | Change | Contents |
|---|---|---|
| `k8s/08-prometheus.yaml` | NEW | ServiceAccount `prometheus`; ClusterRole + ClusterRoleBinding (`pods`: get/list/watch); ConfigMap `prometheus-config` with `prometheus.yml` (global scrape_interval 15s; one job `rag-pods` with `kubernetes_sd_configs: role: pod`, namespace `rag`, relabel_configs for the three annotations); Deployment (1 replica, `prom/prometheus` pinned tag, `emptyDir` at `/prometheus`, args incl. `--web.external-url=http://localhost/prometheus`); Service `prometheus:9090`. |
| `k8s/09-grafana.yaml` | NEW | Deployment (1 replica, `grafana/grafana` pinned tag; env: `GF_SERVER_ROOT_URL=http://localhost/grafana`, `GF_SERVER_SERVE_FROM_SUB_PATH=true`, `GF_AUTH_ANONYMOUS_ENABLED=true`, `GF_AUTH_ANONYMOUS_ORG_ROLE=Admin`); ConfigMaps `grafana-datasources` (Prometheus at `http://prometheus:9090`, default) and `grafana-dashboard-provider` (file provider watching `/var/lib/grafana/dashboards`); Service `grafana:3000`. |
| `k8s/09-grafana-dashboard.yaml` | NEW | ConfigMap `grafana-dashboard-rag` holding `rag-dashboard.json`, mounted at `/var/lib/grafana/dashboards`. Kept as its own file — it is the big reviewable artifact. |
| `k8s/04-api.yaml` | MODIFY | Add the three `prometheus.io/*` annotations to the pod template metadata. Nothing else. |
| `k8s/06-ingress.yaml` | MODIFY | Add a **second Ingress resource** `rag-monitoring` (same file, `---`-separated) with paths `/grafana` → `grafana:3000` and `/prometheus` → `prometheus:9090` (Prefix, no annotations). It must be a separate Ingress because the existing `rag` Ingress carries `rewrite-target: /$2`, and **ingress-nginx annotations apply to every path in their Ingress** — the monitoring apps are sub-path-aware via their own flags and must NOT be rewritten. ingress-nginx merges rules across Ingress resources on the same host. |
| `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md`, memory | MODIFY | Monitoring section (URLs, what's on the dashboard, re-apply steps); PRODUCTION #7 updated (Grafana stood up; production gap = `monitoring` namespace + kube-prometheus-stack + PVC retention + real auth); tutor-brief `✅ Phase 6c DONE` line; memory at close-out. |

**No changes to:** any Python file, tests, compose (monitoring is k8s-only in this phase),
frontend, Qdrant manifests.

## Dashboard panels (provisioned JSON)

1. **Query rate** — `sum(rate(rag_queries_total[5m]))` plus per-pod series
   (`rate(rag_queries_total[5m])` by pod) — shows load-balancing across the 2 replicas.
2. **Refusal rate %** — `100 * sum(rate(rag_refusals_total[5m])) / sum(rate(rag_queries_total[5m]))`.
3. **Retrieval latency** — p50/p95 via
   `histogram_quantile(0.95, sum(rate(rag_retrieval_seconds_bucket[5m])) by (le))`.
4. **Generation latency** — same shape over `rag_generation_seconds_bucket`.
5. **HTTP overview** — request rate + p95 duration from the instrumentator's default
   metrics (`http_request_duration_seconds_*`).
6. **Target health** — `up{job="rag-pods"}` stat panel (expect 2).

## Data flow (runtime)

1. `kubectl apply -f k8s/` → Prometheus starts, its ServiceAccount lists pods in `rag`,
   relabeling keeps the two annotated api pods → scrapes each `:8000/metrics` every 15s.
2. Grafana starts, provisioning loads the datasource + dashboard from ConfigMaps.
3. Browser: `http://localhost/grafana` → dashboard renders live series;
   `http://localhost/prometheus` → Targets page for debugging scrapes.

## Error handling / edge cases

- **Grafana up before Prometheus:** provisioned datasource just errors in the UI until
  Prometheus is reachable — self-heals, no ordering dependency needed.
- **Bad `prometheus.yml`:** Prometheus crash-loops with a parse error in logs — config is
  deliberately minimal (one job); verification step catches it immediately.
- **Sub-path misconfig (classic gotcha):** assets 404 or redirects strip the prefix →
  fixed by the `GF_SERVER_*` env pair and Prometheus `--web.external-url`; the spec pins
  both so the plan can't omit them. The monitoring paths live in a **separate
  no-annotation Ingress** — putting them in the existing `rag` Ingress would apply its
  `rewrite-target: /$2` to them (annotations are per-Ingress, not per-path) and break both UIs.
- **Only 1 target visible:** means annotations landed on one pod template revision only —
  re-apply `04-api.yaml` and check `kubectl get pods -o yaml | grep prometheus.io`.
- **ClusterRole scope:** pods-only, read-only — least privilege for a scraper.

## Verification (runtime; no new tests — no app code changed)

1. `kubectl apply -f k8s/` → `prometheus` and `grafana` pods Ready.
2. `http://localhost/prometheus` → Status→Targets: job `rag-pods` shows **2 endpoints UP**.
3. Fire ~10 queries via the UI/`/api/query`, incl. one out-of-corpus (refusal):
   `rag_queries_total` climbs on both pods; `rag_refusals_total` increments.
4. `http://localhost/grafana` → RAG dashboard renders **without any manual setup**; query
   rate shows the per-pod split; latency panels show non-zero p95s.
5. Backend suite untouched: `pytest -q` still **80 passed, 2 skipped**.

## Out of scope (→ later)

- Alert rules + Alertmanager; Qdrant `/metrics` scrape job; node/cluster metrics
  (kube-state-metrics, node-exporter); Helm / kube-prometheus-stack; Prometheus PVC
  retention; real Grafana auth; separate `monitoring` namespace. → candidates for a
  future hardening pass or Phase 7+.
