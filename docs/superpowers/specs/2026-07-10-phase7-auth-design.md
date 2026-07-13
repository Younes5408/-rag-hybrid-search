# RAG Phase 7 — Authentication (Design)

**Status:** approved (brainstorm complete, 2026-07-10).

**Goal:** Add **end-to-end user authentication** to the RAG app: admin-seeded users log in
and receive a **stateless JWT**; the `/query` endpoint and the Angular UI are protected. No
new infrastructure (no user database, no session store) — the design fits the existing
**stateless `replicas: 2`** API. Grafana/Prometheus auth is explicitly out of scope (remains
the documented monitoring gap).

**Why:** Phase 7 in the roadmap. The app has shipped through Docker → k8s → Qdrant →
Prometheus/Grafana with **zero access control** — `/query` is open to anyone who can reach
the ingress. Auth is the natural next production concern. Learning payoff: password hashing,
JWT issue/verify, FastAPI security dependencies, and an Angular auth flow (service +
interceptor + route guard + login screen) — all without coupling to a database, keeping the
per-replica-stateless property that Phase 6b established.

## Decisions (locked during brainstorming)

1. **Scope: full app-level user auth** (protect the RAG API *and* the UI). App-level, not
   ingress-level. Grafana/Prometheus stay open (documented gap, not this phase).
2. **User model: admin-seeded, login-only.** A small fixed user set provisioned at deploy
   time. **No public registration**, so **no user-writable store** — sidesteps standing up a
   database and keeps the API stateless across replicas.
3. **Token: stateless JWT** (HS256, shared secret from a k8s Secret). Each replica verifies
   independently — no session store. Chosen over server-side sessions specifically to avoid
   adding a shared store (Redis) to a 2-replica deployment.
4. **Protected surface: `/query` only.** `/health` stays open (k8s liveness/readiness
   probes) and `/metrics` stays open (Prometheus scrape from Phase 6c). `/auth/login` is
   public by necessity. Protecting probes/metrics would break existing infra.
5. **No refresh tokens** (YAGNI): a single short-lived access token; the user re-logs in on
   expiry. Documented as an honest gap, not an oversight.
6. **Password hashing: bcrypt** (via passlib). Seed holds only bcrypt hashes, never plaintext.
7. **Frontend token storage: localStorage** — consistent with the existing `HistoryService`.
   The XSS trade-off is documented in PRODUCTION.md.

## Architecture

```
Angular UI                                   FastAPI (rag-api, 2 stateless replicas)
──────────                                   ────────────────────────────────────────
login-page ──POST /api/auth/login──────────▶ POST /auth/login (public)
   │  {username, password}                     UserStore.authenticate (bcrypt verify)
   │  ◀───── {access_token, ...} / 401 ─────   → create_access_token (JWT HS256)
   ▼
AuthService (localStorage: rag-token)
   │
auth.interceptor ──Authorization: Bearer ──▶ /query  Depends(require_user)
   │  (on 401 → clear token, redirect)          decode_access_token (shared secret)
auth.guard (protects Search/History/Stats)      → 200  |  401
```

Shared signing secret (`RAG_JWT_SECRET`) lives in the `rag-secrets` k8s Secret; both replicas
read the same value, so any replica can verify any token. Seeded users (`RAG_USERS`) are read
**once at startup** into an in-memory read-only `UserStore` — no runtime writes, no DB.

## Components (files)

### Backend — new `rag/auth/` package

| Path | Change | Contents |
|---|---|---|
| `rag/auth/__init__.py` | NEW | Package marker. |
| `rag/auth/security.py` | NEW | `hash_password(plain) -> str` and `verify_password(plain, hashed) -> bool` (bcrypt via `passlib`); `create_access_token(subject, secret, expires_minutes) -> str` and `decode_access_token(token, secret) -> dict` (PyJWT, HS256; raises on expired/invalid/tampered). |
| `rag/auth/users.py` | NEW | `SeededUser` (username, password_hash); `UserStore.from_json(raw) -> UserStore` parsing the `RAG_USERS` seed; `UserStore.authenticate(username, password) -> SeededUser | None` (constant-ish: same failure for unknown user vs bad password — no enumeration). |
| `rag/auth/hash.py` | NEW | `python -m rag.auth.hash <password>` → prints a bcrypt hash to paste into the `RAG_USERS` seed. Tiny CLI, no deps beyond `security.py`. |
| `rag/api.py` | MODIFY | Add `POST /auth/login` (request `{username,password}` → `{access_token, token_type:"bearer", expires_in}` or `401`); add a `require_user` FastAPI dependency (extract Bearer, `decode_access_token`, return subject or `401`); attach `Depends(require_user)` to `/query` only. `/health`, `/metrics` unchanged. |
| `rag/config.py` | MODIFY | Add `jwt_secret: str`, `jwt_expire_minutes: int` (default `480`), and the users seed (`RAG_USERS`) to `Settings.from_env()`. |

Composition: `require_user` and the login route read `Settings` (jwt secret/expiry) and the
`UserStore`; both built once via the existing `lru_cache`/`Depends` pattern in `api.py` (mirrors
`get_query_service`).

### Frontend — Angular auth unit (`frontend/src/app/`)

| Path | Change | Contents |
|---|---|---|
| `auth/auth.service.ts` | NEW | `login(username, password): Observable<void>` (POST `/api/auth/login`, store token in `localStorage['rag-token']`); `logout()`; `token(): string | null`; `isLoggedIn(): boolean` (token present & not expired by `exp`). |
| `auth/auth.interceptor.ts` | NEW | Functional `HttpInterceptorFn`: attach `Authorization: Bearer <token>` to `/api/*` requests when a token exists; on `401` response → `AuthService.logout()` + navigate to `/login`. |
| `auth/auth.guard.ts` | NEW | Functional `CanActivateFn`: allow when `isLoggedIn()`, else redirect to `/login`. |
| `login-page/login-page.component.ts(.html)` | NEW | Standalone component: username/password form → `AuthService.login()` → navigate to `/search`; shows an inline error on `401`. |
| `app.routes.ts` | MODIFY | Add `/login` route (public); wrap `/search`, `/history`, `/stats` with `canActivate: [authGuard]`. |
| `app.config.ts` | MODIFY | Register `authInterceptor` via `provideHttpClient(withInterceptors([...]))`. |
| `app.component.ts(.html)` | MODIFY | Show a **Logout** button in the shell header when `isLoggedIn()`; hide the tab bar on the login screen. |

## Data flow (runtime)

1. **Login:** `POST /api/auth/login {username,password}` → `UserStore.authenticate` (bcrypt) →
   on success `create_access_token(sub=username)` → `200 {access_token, token_type:"bearer",
   expires_in}`; on failure `401 {"detail":"invalid credentials"}`.
2. Frontend stores the token, navigates to Search.
3. **Query:** interceptor adds `Bearer` → `/query` `require_user` decodes the JWT with
   `RAG_JWT_SECRET` → valid → handler runs → `200`; invalid/expired/missing → `401`.
4. **Expiry/invalid:** interceptor catches `401` → clears token → redirects to `/login`.

## Error handling / edge cases

- **Bad username vs bad password:** identical `401 "invalid credentials"` — no user enumeration.
- **Missing / malformed / expired / tampered token on `/query`:** `401` (never `500`);
  `decode_access_token` raises a typed error the dependency maps to `401`.
- **Probes & scraping unaffected:** `/health` and `/metrics` carry no dependency; k8s probes
  and Prometheus keep working exactly as in Phase 6c.
- **Empty/garbled `RAG_USERS` seed:** `UserStore.from_json` fails fast at startup with a clear
  error (mirrors the existing config-validation posture) rather than silently allowing no logins.
- **Clock skew on `exp`:** rely on PyJWT's default small leeway; expiry is coarse (8h).

## Testing (TDD)

**Backend (pytest):**
- `security`: `hash_password`→`verify_password` round-trip (and wrong-password rejects);
  `create_access_token`→`decode_access_token` valid round-trip; decode rejects **expired**
  (issue with negative expiry), **tampered** (mutated signature), and **wrong-secret** tokens.
- `users`: `UserStore.from_json` parses a seed; `authenticate` returns the user on valid creds,
  `None` on unknown user and on bad password.
- API: `POST /auth/login` → `200` + token for a seeded test user; `401` for bad creds;
  `/query` → `401` with no/invalid token, `200` with a valid token. **The existing 80 tests
  stay green** — the `/query` tests get a token fixture (test secret + seeded test user).

**Frontend (Karma via Edge):**
- `auth.service`: `login` stores the token; `logout` clears it; `isLoggedIn` reflects presence/expiry.
- `auth.interceptor`: attaches the header when a token exists; on `401` clears token + routes to `/login`.
- `auth.guard`: allows when logged in, redirects otherwise.
- `login-page`: submits creds, navigates on success, shows error on `401`.

## Deployment

- **No new components.** Add `RAG_JWT_SECRET` and `RAG_USERS` to the `rag-secrets` k8s Secret
  (and `.env` for local, compose env for Docker). `replicas: 2` unchanged (stateless).
- Rebuild `rag-frontend:latest` (login UI) and roll `deployment/rag-web`; backend image
  rebuild for the new `rag/auth` package + deps (`PyJWT`, `passlib[bcrypt]`).
- Docs: README auth section (login, seeding a user via `python -m rag.auth.hash`),
  PRODUCTION.md (new auth row + honest gaps), tutor-brief `✅ Phase 7 DONE` line.

## Dependencies (new)

- `PyJWT` (JWT encode/decode, HS256) and `passlib[bcrypt]` (password hashing) — pinned in
  `requirements.txt`; verify install on Python 3.14 (mirrors the qdrant-client/mcp version checks).

## Out of scope (→ later)

- Public self-service registration + a user database; refresh tokens / token revocation;
  roles/permissions (all users are equal); OAuth/SSO/social login; ingress-level or
  Grafana/Prometheus auth; rate limiting / lockout on failed logins; httpOnly-cookie token
  storage. Each is a candidate for a future phase or hardening pass.
