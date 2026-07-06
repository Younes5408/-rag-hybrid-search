# RAG UI — Dark SaaS Redesign (Design)

**Status:** approved (brainstorm complete with visual companion, 2026-07-06).

**Goal:** Rework the Angular UI from the minimal Phase 4 single component into a dark,
SaaS-grade product: Linear-style visual language, a focused single-column layout with a
`Search · History · Stats` tab bar, client-side query history and session stats.
Frontend-only — zero backend changes; the same image/deploy pipeline (compose + k8s)
keeps working.

**Why:** portfolio polish + Angular learning (routing, services, component
decomposition). The current UI (26-line template, default light styling) undersells the
system behind it.

## Decisions (locked during brainstorming — validated visually in the companion)

1. **Visual language: Linear-style dark** (chosen over Vercel-monochrome and
   Stripe-glow). Near-black surfaces, hairline borders, a single restrained indigo
   accent, tight typography, pill chips.
2. **Layout: focused single column + slim tab bar** (merge of the two layout options:
   the focused-search column won, but History and Stats from the app-shell option are
   kept — as header tabs, not a sidebar).
3. **History & Stats are client-side only** (localStorage). No backend changes; no
   parsing of Prometheus `/metrics` (Phase 6c's Grafana owns server-side metrics).

## Design tokens (CSS custom properties in `styles.css`)

| Token | Value | Use |
|---|---|---|
| `--bg` | `#0b0b0f` | page background |
| `--surface` | `#131318` | cards, header, tab bar |
| `--surface-2` | `#16161d` | input background |
| `--surface-3` | `#1c1c25` | chips, active tab |
| `--border` | `#26262f` | hairline borders (`#1f1f28` for subtle dividers `--border-subtle`) |
| `--text` | `#ededf2` | headings |
| `--text-body` | `#d3d3da` | answer text |
| `--text-muted` | `#8b8b96` | placeholders, labels |
| `--text-faint` | `#5c5c66` | timings, timestamps |
| `--accent` | `#5e6ad2` | primary button, focus ring |
| `--accent-soft` | `#8b93e8` | citation markers, links |
| `--danger` | `#e5534b` | error state |

Typeface: **Inter**, self-hosted via `@fontsource/inter` (npm dependency; no external
CDN so the nginx image stays offline-capable). Radii: 10–12px cards, 99px chips.
Focus ring: `0 0 0 3px rgba(94,106,210,.15)`.

## Structure & components

```
Header (sticky): "⌘ Internal Docs Search" … [Search | History | Stats] segmented tabs
Main: centered column, max-width 640px
```

Tabs are Angular **routes** — `''` (search), `'history'`, `'stats'` — via the existing
(currently empty) `app.routes.ts` and a `<router-outlet>`; active tab styled through
`routerLinkActive`.

| Unit | Responsibility |
|---|---|
| `AppComponent` | shell only: header, tab bar, router outlet |
| `SearchPageComponent` | input + Ask; loading **skeleton** card while waiting; answer card (answer text with accent-colored `[n]` citations left as plain text, source chips, timings footer separated by a subtle divider); styled error card; `/` keypress focuses the input (ignored while typing in the input). Records every completed query into `HistoryService`. Re-opens a history entry when navigated to with state. |
| `HistoryPageComponent` | reverse-chronological list of entries (question, source names, relative time, refusal badge when refused); click → navigate to Search tab showing that stored answer (no re-query); empty state ("No questions yet"). |
| `StatsPageComponent` | four stat cards — total queries, avg retrieval ms, avg generation ms, refusal rate % — computed by `HistoryService`; "Clear history" button (confirm via simple two-click pattern); empty state mirrors History. |
| `HistoryService` | localStorage persistence (key `rag-history`), newest-first, **cap 50 entries**; entry = `{question, answer, sources, retrieval_ms, generation_ms, timestamp}`; **refusal detection: `sources.length === 0`**; derived stats + clear(). Storage failures (quota/disabled) degrade silently to in-memory. |
| `rag.service.ts` | unchanged. |

## Data flow

Ask → `RagService.query()` → on success: render answer card + `HistoryService.add(entry)`.
History click → router navigation with the stored entry → Search page renders it
(marked "from history", timings shown from the stored values).
Stats read `HistoryService.stats()` on activation.

## Error handling

- HTTP error → danger-styled card with the existing retry-friendly message; not recorded
  in history.
- localStorage unavailable → service falls back to in-memory (history survives the tab
  session only); no user-facing error.
- Empty question → ignored (current behavior kept).

## Testing / verification

- **Unit (Karma):** `HistoryService` — add/order/cap-at-50/refusal-detection/stats
  computation/clear (localStorage mocked); `AppComponent` spec updated for the shell;
  a rendering spec per page component (skeleton on loading, error card, empty states).
- **Build:** `node node_modules/@angular/cli/bin/ng.js build` clean (container or host CLI).
- **Backend untouched:** `pytest` stays 64 passed (no task touches `rag/`).
- **Deploy check:** rebuild `rag-frontend:latest`, roll it into the running stack
  (compose or k8s `kubectl rollout restart deployment/rag-web -n rag`), verify the new
  UI at http://localhost/ end-to-end (ask → answer → appears in History → Stats update).

## Out of scope (YAGNI)

Answer streaming, auth, light-theme toggle, server-side history, `/metrics` parsing,
mobile-specific layouts beyond the column being naturally responsive, i18n.

## Deliverables

| Path | Change |
|---|---|
| `frontend/src/styles.css` | REWRITE — design tokens + global dark theme + Inter |
| `frontend/package.json` | MODIFY — add `@fontsource/inter` |
| `frontend/src/app/app.component.*` | REWRITE — shell (header, tabs, outlet) |
| `frontend/src/app/app.routes.ts` | MODIFY — three routes |
| `frontend/src/app/search-page/*` | NEW — component + template + styles + spec |
| `frontend/src/app/history-page/*` | NEW |
| `frontend/src/app/stats-page/*` | NEW |
| `frontend/src/app/history.service.ts` + spec | NEW |
| `frontend/src/app/rag.service.ts` | unchanged |
| README / tutor brief / memory | UPDATE at close-out |
