# UI Dark Redesign (Linear-style) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rework the Angular UI into a dark Linear-style SaaS product: design-token theme, `Search · History · Stats` tab routing, three page components, and a localStorage-backed `HistoryService` — frontend-only, backend untouched.

**Architecture:** `AppComponent` becomes a pure shell (header + segmented tab bar + `<router-outlet>`). The current search logic moves into `SearchPageComponent`. `HistoryService` (root-injected) persists completed queries to localStorage (key `rag-history`, newest-first, cap 50), detects refusals (`sources.length === 0`), and derives session stats. `HistoryPageComponent` lists entries and hands a selected entry back to Search via `HistoryService.selected`; `StatsPageComponent` renders four stat cards + clear. All colors come from CSS custom properties in `styles.css`; Inter is self-hosted via `@fontsource/inter`.

**Tech Stack:** Angular 19 standalone components + provideRouter (already configured in `app.config.ts`), Karma/Jasmine (ChromeHeadless), `@fontsource/inter`, existing `RagService` (unchanged).

## Global Constraints

- **Repo root:** `C:/Users/abd/Desktop/RAG hybrid Search`, branch `main` (commit per task; never push unless asked).
- **Commit identity (user mandate):** author as `Lyazidi Younes <197488127+Younes5408@users.noreply.github.com>` (already in repo git config) and **NEVER add `Co-Authored-By` trailers**.
- **Angular CLI invocation:** host Node is 24.14.x → always `node node_modules/@angular/cli/bin/ng.js <cmd>` from `frontend/` (never `npx ng`/`npm run`).
- Tests: `node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless`.
- **Design tokens (exact values from the spec)** — bg `#0b0b0f`, surface `#131318`, surface-2 `#16161d`, surface-3 `#1c1c25`, border `#26262f`, border-subtle `#1f1f28`, text `#ededf2`, text-body `#d3d3da`, text-muted `#8b8b96`, text-faint `#5c5c66`, accent `#5e6ad2`, accent-soft `#8b93e8`, danger `#e5534b`. Radii 10–12px cards / 99px chips. Focus ring `0 0 0 3px rgba(94,106,210,.15)`.
- **No backend changes**: nothing under `rag/` or `tests/` may be touched; `rag.service.ts` unchanged.
- **No external CDNs** (fonts self-hosted). History cap **50**. Refusal = `sources.length === 0`. localStorage key `rag-history`; storage failures degrade silently to in-memory.

---

## File Structure

```
frontend/
  package.json                       # MODIFY: add @fontsource/inter (T1)
  src/index.html                     # MODIFY: title (T1)
  src/styles.css                     # REWRITE: tokens + global dark theme (T1)
  src/app/
    history.service.ts               # NEW (T2)  — persistence + stats + selected handoff
    history.service.spec.ts          # NEW (T2)
    search-page/
      search-page.component.ts       # NEW (T3)  — moved+extended search logic
      search-page.component.html     # NEW (T3)
      search-page.component.css      # NEW (T3)
      search-page.component.spec.ts  # NEW (T3)
    history-page/
      history-page.component.ts      # NEW (T4)
      history-page.component.html    # NEW (T4)
      history-page.component.css     # NEW (T4)
      history-page.component.spec.ts # NEW (T4)
    stats-page/
      stats-page.component.ts        # NEW (T4)
      stats-page.component.html      # NEW (T4)
      stats-page.component.css       # NEW (T4)
      stats-page.component.spec.ts   # NEW (T4)
    app.component.ts/.html/.css      # REWRITE (T5): shell
    app.component.spec.ts            # REWRITE (T5)
    app.routes.ts                    # MODIFY (T5): 3 routes
    rag.service.ts                   # unchanged
README.md, docs/learning/rag-tutor-brief.md, memory  # T6 close-out
```

Old `app.component.html/.css` content is superseded; the search form markup is recreated (restyled) in `search-page/`.

---

## Task 1: Theme foundation — tokens, Inter, global styles

**Files:**
- Modify: `frontend/package.json` (dependency added via npm)
- Modify: `frontend/src/index.html`
- Rewrite: `frontend/src/styles.css`

**Interfaces:**
- Produces: CSS custom properties (`--bg`, `--surface`, `--surface-2`, `--surface-3`, `--border`, `--border-subtle`, `--text`, `--text-body`, `--text-muted`, `--text-faint`, `--accent`, `--accent-soft`, `--danger`) and shared classes `.card`, `.chip`, `.btn-primary`, `.input` consumed by every component in T3–T5.

- [ ] **Step 1: Install the font package**

Run (from `frontend/`): `cd frontend && npm install @fontsource/inter && cd ..`
Expected: `package.json` gains `"@fontsource/inter"` under dependencies; lockfile updated.

- [ ] **Step 2: Set the page title in `frontend/src/index.html`**

Change `<title>Frontend</title>` to `<title>Internal Docs Search</title>` (rest of the file unchanged).

- [ ] **Step 3: Rewrite `frontend/src/styles.css`**

```css
/* Design tokens — Linear-style dark theme (single source of truth for color) */
@import '@fontsource/inter/400.css';
@import '@fontsource/inter/500.css';
@import '@fontsource/inter/600.css';

:root {
  --bg: #0b0b0f;
  --surface: #131318;
  --surface-2: #16161d;
  --surface-3: #1c1c25;
  --border: #26262f;
  --border-subtle: #1f1f28;
  --text: #ededf2;
  --text-body: #d3d3da;
  --text-muted: #8b8b96;
  --text-faint: #5c5c66;
  --accent: #5e6ad2;
  --accent-soft: #8b93e8;
  --danger: #e5534b;
  --focus-ring: 0 0 0 3px rgba(94, 106, 210, 0.15);
}

* { box-sizing: border-box; }

html, body { height: 100%; }

body {
  margin: 0;
  background: var(--bg);
  color: var(--text-body);
  font-family: 'Inter', system-ui, -apple-system, sans-serif;
  font-size: 15px;
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}

/* Shared building blocks */
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
}

.chip {
  display: inline-block;
  background: var(--surface-3);
  border: 1px solid var(--border);
  border-radius: 99px;
  color: var(--text-muted);
  font-size: 12px;
  padding: 2px 12px;
}

.btn-primary {
  background: var(--accent);
  border: none;
  border-radius: 10px;
  color: #fff;
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  padding: 10px 20px;
  transition: opacity 0.15s;
}
.btn-primary:hover:not(:disabled) { opacity: 0.9; }
.btn-primary:disabled { opacity: 0.5; cursor: default; }

.input {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 10px;
  color: var(--text);
  font-family: inherit;
  font-size: 14px;
  outline: none;
  padding: 10px 14px;
  width: 100%;
}
.input::placeholder { color: var(--text-muted); }
.input:focus { border-color: var(--accent); box-shadow: var(--focus-ring); }
```

- [ ] **Step 4: Build to verify the theme compiles**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js build && cd ..`
Expected: `Application bundle generation complete` — no errors (the app still renders the old component; global dark background now applies).

- [ ] **Step 5: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/index.html frontend/src/styles.css
git commit -m "feat(ui): dark theme foundation — design tokens, self-hosted Inter, shared classes"
```

---

## Task 2: HistoryService (TDD)

**Files:**
- Create: `frontend/src/app/history.service.spec.ts`
- Create: `frontend/src/app/history.service.ts`

**Interfaces:**
- Consumes: `QueryResponse` shape from `rag.service.ts` (`{answer, sources, retrieval_ms, generation_ms}`) — only as field inspiration; the service defines its own entry type.
- Produces (consumed by T3–T5):
  - `interface HistoryEntry { question: string; answer: string; sources: string[]; retrieval_ms: number; generation_ms: number; timestamp: number; }`
  - `interface HistoryStats { total: number; avgRetrievalMs: number; avgGenerationMs: number; refusalRate: number; }` (rates/averages rounded to whole numbers; refusalRate is 0–100)
  - `class HistoryService { selected?: HistoryEntry; list(): HistoryEntry[]; add(e: HistoryEntry): void; stats(): HistoryStats; clear(): void; isRefusal(e: HistoryEntry): boolean; }`

- [ ] **Step 1: Write the failing spec `frontend/src/app/history.service.spec.ts`**

```typescript
import { HistoryService, HistoryEntry } from './history.service';

function entry(over: Partial<HistoryEntry> = {}): HistoryEntry {
  return {
    question: 'How many PTO days?',
    answer: '20 days [1].',
    sources: ['hr_pto_policy.md'],
    retrieval_ms: 100,
    generation_ms: 300,
    timestamp: Date.now(),
    ...over,
  };
}

describe('HistoryService', () => {
  let service: HistoryService;

  beforeEach(() => {
    localStorage.removeItem('rag-history');
    service = new HistoryService();
  });

  it('starts empty', () => {
    expect(service.list()).toEqual([]);
  });

  it('adds entries newest-first', () => {
    service.add(entry({ question: 'first' }));
    service.add(entry({ question: 'second' }));
    expect(service.list()[0].question).toBe('second');
    expect(service.list().length).toBe(2);
  });

  it('persists to localStorage and reloads', () => {
    service.add(entry({ question: 'persisted' }));
    const fresh = new HistoryService();
    expect(fresh.list()[0].question).toBe('persisted');
  });

  it('caps history at 50 entries', () => {
    for (let i = 0; i < 55; i++) service.add(entry({ question: `q${i}` }));
    expect(service.list().length).toBe(50);
    expect(service.list()[0].question).toBe('q54'); // newest kept
  });

  it('detects refusals by empty sources', () => {
    expect(service.isRefusal(entry({ sources: [] }))).toBeTrue();
    expect(service.isRefusal(entry())).toBeFalse();
  });

  it('computes stats (rounded, refusalRate as percent)', () => {
    service.add(entry({ retrieval_ms: 100, generation_ms: 300 }));
    service.add(entry({ retrieval_ms: 200, generation_ms: 500, sources: [] }));
    const s = service.stats();
    expect(s.total).toBe(2);
    expect(s.avgRetrievalMs).toBe(150);
    expect(s.avgGenerationMs).toBe(400);
    expect(s.refusalRate).toBe(50);
  });

  it('stats on empty history are all zero', () => {
    expect(service.stats()).toEqual({ total: 0, avgRetrievalMs: 0, avgGenerationMs: 0, refusalRate: 0 });
  });

  it('clear() empties list and storage', () => {
    service.add(entry());
    service.clear();
    expect(service.list()).toEqual([]);
    expect(new HistoryService().list()).toEqual([]);
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: FAIL — cannot resolve `./history.service`.

- [ ] **Step 3: Implement `frontend/src/app/history.service.ts`**

```typescript
import { Injectable } from '@angular/core';

export interface HistoryEntry {
  question: string;
  answer: string;
  sources: string[];
  retrieval_ms: number;
  generation_ms: number;
  timestamp: number;
}

export interface HistoryStats {
  total: number;
  avgRetrievalMs: number;
  avgGenerationMs: number;
  refusalRate: number; // percent 0-100
}

const STORAGE_KEY = 'rag-history';
const MAX_ENTRIES = 50;

@Injectable({ providedIn: 'root' })
export class HistoryService {
  /** Set by the History page, consumed (and cleared) by the Search page. */
  selected?: HistoryEntry;

  private entries: HistoryEntry[] = this.load();

  list(): HistoryEntry[] {
    return this.entries;
  }

  add(e: HistoryEntry): void {
    this.entries = [e, ...this.entries].slice(0, MAX_ENTRIES);
    this.save();
  }

  isRefusal(e: HistoryEntry): boolean {
    return e.sources.length === 0;
  }

  stats(): HistoryStats {
    const n = this.entries.length;
    if (n === 0) return { total: 0, avgRetrievalMs: 0, avgGenerationMs: 0, refusalRate: 0 };
    const sum = (f: (e: HistoryEntry) => number) => this.entries.reduce((a, e) => a + f(e), 0);
    return {
      total: n,
      avgRetrievalMs: Math.round(sum((e) => e.retrieval_ms) / n),
      avgGenerationMs: Math.round(sum((e) => e.generation_ms) / n),
      refusalRate: Math.round((this.entries.filter((e) => this.isRefusal(e)).length / n) * 100),
    };
  }

  clear(): void {
    this.entries = [];
    this.save();
  }

  // localStorage may be unavailable (quota, disabled): degrade to in-memory silently.
  private load(): HistoryEntry[] {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
    } catch {
      return [];
    }
  }

  private save(): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.entries));
    } catch {
      /* in-memory only */
    }
  }
}
```

- [ ] **Step 4: Run tests to verify pass**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: all `HistoryService` specs pass (existing AppComponent specs still pass — untouched so far).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/app/history.service.ts frontend/src/app/history.service.spec.ts
git commit -m "feat(ui): HistoryService — localStorage persistence, 50-entry cap, refusal stats (TDD)"
```

---

## Task 3: SearchPageComponent

**Files:**
- Create: `frontend/src/app/search-page/search-page.component.ts`, `.html`, `.css`, `.spec.ts`

**Interfaces:**
- Consumes: `RagService.query(question): Observable<QueryResponse>`; `HistoryService.add()`, `.selected`, `.isRefusal()`.
- Produces: standalone `SearchPageComponent` (routed at `''` in T5). Public fields used by the template/tests: `question: string`, `result?: QueryResponse`, `loading: boolean`, `error: string`, `fromHistory: boolean`, `ask(): void`.

- [ ] **Step 1: Write the failing spec `frontend/src/app/search-page/search-page.component.spec.ts`**

```typescript
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { SearchPageComponent } from './search-page.component';
import { HistoryService } from '../history.service';

describe('SearchPageComponent', () => {
  let history: HistoryService;

  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({
      imports: [SearchPageComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    history = TestBed.inject(HistoryService);
  });

  it('does not query when the question is blank', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const cmp = fixture.componentInstance;
    cmp.question = '   ';
    cmp.ask();
    expect(cmp.loading).toBe(false);
    expect(cmp.result).toBeUndefined();
  });

  it('shows a skeleton while loading', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const cmp = fixture.componentInstance;
    cmp.question = 'How many PTO days?';
    cmp.ask();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.skeleton')).toBeTruthy();
  });

  it('renders the answer and records it in history', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const httpMock = TestBed.inject(HttpTestingController);
    const cmp = fixture.componentInstance;
    cmp.question = 'How many PTO days?';
    cmp.ask();
    httpMock.expectOne('/api/query').flush({
      answer: '20 days [1].', sources: ['hr_pto_policy.md'],
      retrieval_ms: 87, generation_ms: 355,
    });
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.answer')?.textContent).toContain('20 days');
    expect(el.querySelector('.chip')?.textContent).toContain('hr_pto_policy.md');
    expect(history.list().length).toBe(1);
    expect(history.list()[0].question).toBe('How many PTO days?');
  });

  it('shows an error card on HTTP failure and records nothing', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const httpMock = TestBed.inject(HttpTestingController);
    const cmp = fixture.componentInstance;
    cmp.question = 'anything';
    cmp.ask();
    httpMock.expectOne('/api/query').flush('boom', { status: 500, statusText: 'Server Error' });
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.error-card')).toBeTruthy();
    expect(history.list().length).toBe(0);
  });

  it('displays a pre-selected history entry without querying', () => {
    history.selected = {
      question: 'old q', answer: 'old a', sources: ['doc.md'],
      retrieval_ms: 10, generation_ms: 20, timestamp: Date.now(),
    };
    const fixture = TestBed.createComponent(SearchPageComponent);
    fixture.detectChanges();
    const cmp = fixture.componentInstance;
    expect(cmp.result?.answer).toBe('old a');
    expect(cmp.fromHistory).toBeTrue();
    expect(history.selected).toBeUndefined(); // consumed
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: FAIL — cannot resolve `./search-page.component`.

- [ ] **Step 3: Implement the component `frontend/src/app/search-page/search-page.component.ts`**

```typescript
import { Component, HostListener, OnInit, ViewChild, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RagService, QueryResponse } from '../rag.service';
import { HistoryService } from '../history.service';

@Component({
  selector: 'app-search-page',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './search-page.component.html',
  styleUrl: './search-page.component.css',
})
export class SearchPageComponent implements OnInit {
  question = '';
  result?: QueryResponse;
  loading = false;
  error = '';
  fromHistory = false;

  @ViewChild('searchInput') searchInput?: ElementRef<HTMLInputElement>;

  constructor(private rag: RagService, private history: HistoryService) {}

  ngOnInit(): void {
    // Arriving from the History tab: show the stored entry, no re-query.
    const sel = this.history.selected;
    if (sel) {
      this.history.selected = undefined;
      this.question = sel.question;
      this.result = {
        answer: sel.answer, sources: sel.sources,
        retrieval_ms: sel.retrieval_ms, generation_ms: sel.generation_ms,
      };
      this.fromHistory = true;
    }
  }

  // SaaS affordance: "/" focuses the search box (unless already typing in a field).
  @HostListener('document:keydown./', ['$event'])
  focusSearch(ev: KeyboardEvent): void {
    const target = ev.target as HTMLElement;
    if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA') return;
    ev.preventDefault();
    this.searchInput?.nativeElement.focus();
  }

  ask(): void {
    const q = this.question.trim();
    if (!q) return;
    this.loading = true;
    this.error = '';
    this.result = undefined;
    this.fromHistory = false;
    this.rag.query(q).subscribe({
      next: (r) => {
        this.result = r;
        this.loading = false;
        this.history.add({ question: q, ...r, timestamp: Date.now() });
      },
      error: () => {
        this.error = 'Request failed — is the API reachable?';
        this.loading = false;
      },
    });
  }
}
```

- [ ] **Step 4: Template `frontend/src/app/search-page/search-page.component.html`**

```html
<form class="ask-row" (ngSubmit)="ask()">
  <input #searchInput class="input" [(ngModel)]="question" name="q"
         placeholder="Ask about HR, security, expenses…  ( / to focus )"
         autocomplete="off" />
  <button class="btn-primary" type="submit" [disabled]="loading">
    {{ loading ? 'Searching…' : 'Ask' }}
  </button>
</form>

<div class="card skeleton" *ngIf="loading" aria-hidden="true">
  <div class="sk-line w80"></div>
  <div class="sk-line w95"></div>
  <div class="sk-line w60"></div>
</div>

<div class="card error-card" *ngIf="error">{{ error }}</div>

<section class="card result" *ngIf="result">
  <p class="from-history" *ngIf="fromHistory">from history</p>
  <p class="answer">{{ result.answer }}</p>
  <footer class="result-footer">
    <span class="sources">
      <span class="chip" *ngFor="let s of result.sources">📄 {{ s }}</span>
      <span class="chip refused" *ngIf="!result.sources.length">no sources — refused</span>
    </span>
    <span class="timing">{{ result.retrieval_ms }} ms retrieval · {{ result.generation_ms }} ms generation</span>
  </footer>
</section>
```

- [ ] **Step 5: Styles `frontend/src/app/search-page/search-page.component.css`**

```css
.ask-row { display: flex; gap: 8px; margin-bottom: 16px; }
.ask-row .input { flex: 1; }

.answer { color: var(--text-body); margin: 0; white-space: pre-line; }

.from-history {
  color: var(--text-faint);
  font-size: 11px;
  letter-spacing: 0.08em;
  margin: 0 0 8px;
  text-transform: uppercase;
}

.result-footer {
  align-items: center;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  gap: 12px;
  justify-content: space-between;
  margin-top: 16px;
  padding-top: 12px;
}
.sources { display: flex; flex-wrap: wrap; gap: 6px; }
.chip.refused { color: var(--danger); border-color: var(--danger); }
.timing { color: var(--text-faint); font-size: 12px; white-space: nowrap; }

.error-card { border-color: var(--danger); color: var(--danger); }

/* Loading skeleton */
.sk-line {
  background: linear-gradient(90deg, var(--surface-3) 25%, var(--surface-2) 50%, var(--surface-3) 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s infinite;
  border-radius: 6px;
  height: 12px;
  margin-bottom: 10px;
}
.sk-line:last-child { margin-bottom: 0; }
.w80 { width: 80%; } .w95 { width: 95%; } .w60 { width: 60%; }
@keyframes shimmer { to { background-position: -200% 0; } }
```

- [ ] **Step 6: Run tests to verify pass**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: all SearchPage specs pass; HistoryService + old AppComponent specs still green.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/app/search-page/
git commit -m "feat(ui): SearchPage — skeleton loading, error card, refusal chip, '/' shortcut, history recording"
```

---

## Task 4: HistoryPage + StatsPage

**Files:**
- Create: `frontend/src/app/history-page/history-page.component.ts`, `.html`, `.css`, `.spec.ts`
- Create: `frontend/src/app/stats-page/stats-page.component.ts`, `.html`, `.css`, `.spec.ts`

**Interfaces:**
- Consumes: `HistoryService.list()`, `.selected`, `.isRefusal()`, `.stats()`, `.clear()`; `Router.navigateByUrl('/')`.
- Produces: standalone `HistoryPageComponent`, `StatsPageComponent` (routed at `'history'` / `'stats'` in T5).

- [ ] **Step 1: Write the failing specs**

`frontend/src/app/history-page/history-page.component.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { HistoryPageComponent } from './history-page.component';
import { HistoryService, HistoryEntry } from '../history.service';

const E: HistoryEntry = {
  question: 'How many PTO days?', answer: '20 [1].', sources: ['hr_pto_policy.md'],
  retrieval_ms: 87, generation_ms: 355, timestamp: Date.now() - 120_000,
};

describe('HistoryPageComponent', () => {
  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({
      imports: [HistoryPageComponent],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('shows an empty state when there is no history', () => {
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.empty')?.textContent).toContain('No questions yet');
  });

  it('lists entries with relative time', () => {
    TestBed.inject(HistoryService).add(E);
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.entry .question')?.textContent).toContain('PTO days');
    expect(el.querySelector('.entry .meta')?.textContent).toContain('min ago');
  });

  it('open() stores the selection and navigates home', () => {
    const history = TestBed.inject(HistoryService);
    history.add(E);
    const router = TestBed.inject(Router);
    const nav = spyOn(router, 'navigateByUrl');
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.componentInstance.open(history.list()[0]);
    expect(history.selected?.question).toBe(E.question);
    expect(nav).toHaveBeenCalledWith('/');
  });
});
```

`frontend/src/app/stats-page/stats-page.component.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { StatsPageComponent } from './stats-page.component';
import { HistoryService } from '../history.service';

describe('StatsPageComponent', () => {
  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({ imports: [StatsPageComponent] }).compileComponents();
  });

  it('renders four stat cards from the service', () => {
    TestBed.inject(HistoryService).add({
      question: 'q', answer: 'a', sources: [],
      retrieval_ms: 100, generation_ms: 200, timestamp: Date.now(),
    });
    const fixture = TestBed.createComponent(StatsPageComponent);
    fixture.detectChanges();
    const values = Array.from(fixture.nativeElement.querySelectorAll('.stat-value'))
      .map((n) => (n as HTMLElement).textContent?.trim());
    expect(values.length).toBe(4);
    expect(values[0]).toContain('1');     // total
    expect(values[3]).toContain('100');   // refusal rate % (single refused entry)
  });

  it('clear requires two clicks and then empties history', () => {
    const history = TestBed.inject(HistoryService);
    history.add({ question: 'q', answer: 'a', sources: ['s.md'], retrieval_ms: 1, generation_ms: 2, timestamp: Date.now() });
    const fixture = TestBed.createComponent(StatsPageComponent);
    fixture.detectChanges();
    const cmp = fixture.componentInstance;
    cmp.clear();                 // arms
    expect(history.list().length).toBe(1);
    cmp.clear();                 // confirms
    expect(history.list().length).toBe(0);
  });
});
```

- [ ] **Step 2: Run to verify both fail**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: FAIL — cannot resolve the two new components.

- [ ] **Step 3: Implement HistoryPage**

`frontend/src/app/history-page/history-page.component.ts`:
```typescript
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { HistoryService, HistoryEntry } from '../history.service';

@Component({
  selector: 'app-history-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './history-page.component.html',
  styleUrl: './history-page.component.css',
})
export class HistoryPageComponent {
  constructor(public history: HistoryService, private router: Router) {}

  open(e: HistoryEntry): void {
    this.history.selected = e;
    this.router.navigateByUrl('/');
  }

  timeAgo(ts: number): string {
    const s = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (s < 60) return 'just now';
    const m = Math.floor(s / 60);
    if (m < 60) return `${m} min ago`;
    const h = Math.floor(m / 60);
    if (h < 24) return `${h} h ago`;
    return `${Math.floor(h / 24)} d ago`;
  }
}
```

`frontend/src/app/history-page/history-page.component.html`:
```html
<p class="label">History — click any entry to re-open it</p>

<p class="empty" *ngIf="!history.list().length">No questions yet — ask something on the Search tab.</p>

<button class="card entry" *ngFor="let e of history.list()" (click)="open(e)" type="button">
  <span class="question">{{ e.question }}</span>
  <span class="meta">
    <span class="refused" *ngIf="history.isRefusal(e)">refused</span>
    {{ e.sources.join(', ') || 'no sources' }} · {{ timeAgo(e.timestamp) }}
  </span>
</button>
```

`frontend/src/app/history-page/history-page.component.css`:
```css
.label {
  color: var(--text-muted);
  font-size: 11px;
  letter-spacing: 0.08em;
  margin: 0 0 12px;
  text-transform: uppercase;
}
.empty { color: var(--text-muted); }

.entry {
  cursor: pointer;
  display: block;
  font-family: inherit;
  margin-bottom: 8px;
  padding: 12px 16px;
  text-align: left;
  transition: border-color 0.15s;
  width: 100%;
}
.entry:hover { border-color: var(--accent); }
.entry .question { color: var(--text-body); display: block; font-size: 14px; }
.entry .meta { color: var(--text-faint); display: block; font-size: 12px; margin-top: 4px; }
.entry .refused { color: var(--danger); margin-right: 6px; }
```

- [ ] **Step 4: Implement StatsPage**

`frontend/src/app/stats-page/stats-page.component.ts`:
```typescript
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HistoryService } from '../history.service';

@Component({
  selector: 'app-stats-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './stats-page.component.html',
  styleUrl: './stats-page.component.css',
})
export class StatsPageComponent {
  clearArmed = false;

  constructor(public history: HistoryService) {}

  // Two-click confirm: first click arms, second clears.
  clear(): void {
    if (!this.clearArmed) {
      this.clearArmed = true;
      return;
    }
    this.history.clear();
    this.clearArmed = false;
  }
}
```

`frontend/src/app/stats-page/stats-page.component.html`:
```html
<p class="label">Stats — computed from your session history</p>

<div class="stats-grid">
  <div class="card stat">
    <div class="stat-value">{{ history.stats().total }}</div>
    <div class="stat-label">queries</div>
  </div>
  <div class="card stat">
    <div class="stat-value">{{ history.stats().avgRetrievalMs }}<span class="unit"> ms</span></div>
    <div class="stat-label">avg retrieval</div>
  </div>
  <div class="card stat">
    <div class="stat-value">{{ history.stats().avgGenerationMs }}<span class="unit"> ms</span></div>
    <div class="stat-label">avg generation</div>
  </div>
  <div class="card stat">
    <div class="stat-value">{{ history.stats().refusalRate }}<span class="unit">%</span></div>
    <div class="stat-label">refusals</div>
  </div>
</div>

<button class="clear-btn" type="button" (click)="clear()" *ngIf="history.stats().total">
  {{ clearArmed ? 'Click again to confirm' : 'Clear history' }}
</button>
```

`frontend/src/app/stats-page/stats-page.component.css`:
```css
.label {
  color: var(--text-muted);
  font-size: 11px;
  letter-spacing: 0.08em;
  margin: 0 0 12px;
  text-transform: uppercase;
}

.stats-grid { display: grid; gap: 8px; grid-template-columns: repeat(4, 1fr); }
.stat { padding: 16px 12px; text-align: center; }
.stat-value { color: var(--text); font-size: 22px; font-weight: 600; }
.stat-value .unit { color: var(--text-muted); font-size: 12px; font-weight: 400; }
.stat-label { color: var(--text-muted); font-size: 11px; margin-top: 4px; }

.clear-btn {
  background: none;
  border: 1px solid var(--border);
  border-radius: 10px;
  color: var(--text-muted);
  cursor: pointer;
  font-family: inherit;
  font-size: 12px;
  margin-top: 16px;
  padding: 8px 14px;
}
.clear-btn:hover { border-color: var(--danger); color: var(--danger); }

@media (max-width: 560px) { .stats-grid { grid-template-columns: repeat(2, 1fr); } }
```

- [ ] **Step 5: Run tests to verify pass**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && cd ..`
Expected: all new specs pass; suite fully green.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/app/history-page/ frontend/src/app/stats-page/
git commit -m "feat(ui): History and Stats pages — entry re-open, stat cards, two-click clear"
```

---

## Task 5: Shell + routes (AppComponent rewrite)

**Files:**
- Modify: `frontend/src/app/app.routes.ts`
- Rewrite: `frontend/src/app/app.component.ts`, `.html`, `.css`
- Rewrite: `frontend/src/app/app.component.spec.ts`

**Interfaces:**
- Consumes: the three page components (T3/T4).
- Produces: the routed app — `''` → SearchPage, `'history'` → HistoryPage, `'stats'` → StatsPage.

- [ ] **Step 1: Routes `frontend/src/app/app.routes.ts`**

```typescript
import { Routes } from '@angular/router';
import { SearchPageComponent } from './search-page/search-page.component';
import { HistoryPageComponent } from './history-page/history-page.component';
import { StatsPageComponent } from './stats-page/stats-page.component';

export const routes: Routes = [
  { path: '', component: SearchPageComponent },
  { path: 'history', component: HistoryPageComponent },
  { path: 'stats', component: StatsPageComponent },
  { path: '**', redirectTo: '' },
];
```

- [ ] **Step 2: Shell component `frontend/src/app/app.component.ts`**

```typescript
import { Component } from '@angular/core';
import { RouterOutlet, RouterLink, RouterLinkActive } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent {}
```

- [ ] **Step 3: Shell template `frontend/src/app/app.component.html`**

```html
<header class="topbar">
  <div class="topbar-inner">
    <h1 class="brand">⌘ Internal Docs Search</h1>
    <nav class="tabs">
      <a routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: true }">Search</a>
      <a routerLink="/history" routerLinkActive="active">History</a>
      <a routerLink="/stats" routerLinkActive="active">Stats</a>
    </nav>
  </div>
</header>

<main class="page">
  <router-outlet />
</main>
```

- [ ] **Step 4: Shell styles `frontend/src/app/app.component.css`**

```css
.topbar {
  background: rgba(11, 11, 15, 0.85);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border-subtle);
  position: sticky;
  top: 0;
  z-index: 10;
}
.topbar-inner {
  align-items: center;
  display: flex;
  justify-content: space-between;
  margin: 0 auto;
  max-width: 640px;
  padding: 14px 16px;
}
.brand {
  color: var(--text);
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -0.02em;
  margin: 0;
}

.tabs {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  display: flex;
  gap: 2px;
  padding: 2px;
}
.tabs a {
  border-radius: 6px;
  color: var(--text-muted);
  font-size: 12px;
  padding: 4px 12px;
  text-decoration: none;
  transition: color 0.15s, background 0.15s;
}
.tabs a:hover { color: var(--text-body); }
.tabs a.active { background: var(--surface-3); color: var(--text); }

.page {
  margin: 0 auto;
  max-width: 640px;
  padding: 28px 16px 48px;
}
```

- [ ] **Step 5: Rewrite `frontend/src/app/app.component.spec.ts`** (old heading/ask tests moved to SearchPage in T3)

```typescript
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { AppComponent } from './app.component';
import { routes } from './app.routes';

describe('AppComponent (shell)', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideRouter(routes)],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(AppComponent);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('renders the brand and the three tabs', () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.brand')?.textContent).toContain('Internal Docs Search');
    const tabs = Array.from(el.querySelectorAll('.tabs a')).map((a) => a.textContent?.trim());
    expect(tabs).toEqual(['Search', 'History', 'Stats']);
  });
});
```

- [ ] **Step 6: Full test + build**

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless && node node_modules/@angular/cli/bin/ng.js build && cd ..`
Expected: all specs green; `Application bundle generation complete`.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/app/app.component.ts frontend/src/app/app.component.html frontend/src/app/app.component.css frontend/src/app/app.component.spec.ts frontend/src/app/app.routes.ts
git commit -m "feat(ui): app shell — sticky header, segmented tab routing to Search/History/Stats"
```

---

## Task 6: Deploy check + docs close-out

**Files:**
- Modify: `README.md` (Web UI section), `docs/learning/rag-tutor-brief.md` (status), memory `rag-project-state.md`

- [ ] **Step 1: Rebuild the frontend image and roll it into the running k8s stack**

```bash
docker build -t rag-frontend:latest ./frontend
kubectl rollout restart deployment/rag-web -n rag
kubectl rollout status deployment/rag-web -n rag --timeout=120s
```
Expected: build completes; rollout `successfully rolled out`.
> SPA note: the `**` redirect keeps deep links (`/history`, `/stats`) working because the container nginx already has the `try_files … /index.html` fallback.

- [ ] **Step 2: Verify the new UI end-to-end (PowerShell for HTTP)**

- `Invoke-WebRequest http://localhost/` → 200.
- Manual browser check at http://localhost/: dark theme renders, ask a question → answer card, entry appears under History, Stats update, `/` focuses the input.
- Backend untouched: `./.venv/Scripts/python.exe -m pytest -q` → `64 passed`.

- [ ] **Step 3: Update docs**

- `README.md` Web UI (Phase 4) section: add one sentence — the UI is now a dark Linear-style app with Search/History/Stats tabs; history/stats are client-side (localStorage).
- `docs/learning/rag-tutor-brief.md`: add a `✅ UI dark redesign DONE` line under status (Angular lessons: routing, standalone components, root-injected services, localStorage).
- Memory `rag-project-state.md`: note the redesign done + component layout, under Status.

- [ ] **Step 4: Commit**

```bash
git add README.md docs/learning/rag-tutor-brief.md
git commit -m "docs: UI dark redesign complete — tabs, history/stats, deploy verified"
```

---

## Self-Review (author checklist — completed)

**Spec coverage:** tokens exact (T1 css matches spec table) ✓; Inter self-hosted (T1) ✓; tabs as routes (T5) ✓; SearchPage skeleton/error/`/`-shortcut/refusal-chip/history-record/history-reopen (T3) ✓; HistoryPage list+relative-time+refusal-badge+empty (T4) ✓; StatsPage 4 cards+two-click clear+empty handled by `*ngIf total` (T4) ✓; HistoryService cap50/refusal/stats/silent-degrade (T2, TDD) ✓; rag.service.ts untouched ✓; backend untouched + pytest check (T6) ✓; deploy check via image rebuild + rollout (T6) ✓; docs/memory (T6) ✓.

**Placeholder scan:** none — every file complete.

**Type consistency:** `HistoryEntry`/`HistoryStats` fields identical across T2 spec/impl and T3–T5 usage; `history.selected` set in T4 `open()`, consumed in T3 `ngOnInit`; route paths `''`/`'history'`/`'stats'` match `routerLink`s; class names in specs (`.skeleton`, `.error-card`, `.chip`, `.entry`, `.stat-value`, `.empty`, `.brand`, `.tabs a`) all exist in the corresponding templates/styles. ✓
