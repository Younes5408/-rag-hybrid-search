# RAG Phase 7 — Authentication Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add end-to-end user authentication — admin-seeded users log in for a stateless JWT that protects the FastAPI `/query` endpoint and the Angular UI, with no new infrastructure.

**Architecture:** A small backend `rag/auth/` package (bcrypt password hashing + PyJWT HS256 tokens + an in-memory seeded `UserStore`) exposes `POST /auth/login` and a `require_user` dependency guarding `/query` only. The Angular app gets an `AuthService` (localStorage token), a functional HTTP interceptor (attaches Bearer, handles 401), a route guard, and a login page. The shared signing secret lives in the existing `rag-secrets` Secret so both stateless API replicas verify independently.

**Tech Stack:** FastAPI, PyJWT (HS256), passlib[bcrypt], pytest; Angular v19 (standalone components, functional interceptor/guard), Karma via Edge.

## Global Constraints

- **Protect `/query` only.** `/health` (k8s probes) and `/metrics` (Prometheus scrape) stay open. `/auth/login` is public.
- **Stateless JWT, HS256**, signed with `RAG_JWT_SECRET` (shared secret). No session store, no DB — `replicas: 2` unaffected.
- **Admin-seeded, login-only.** Users come from `RAG_USERS` (JSON `[{"username","password_hash"}]`) read once at startup. No registration, no runtime writes.
- **Passwords: bcrypt via passlib.** Seed holds only bcrypt hashes, never plaintext.
- **Token expiry:** `RAG_JWT_EXPIRE_MINUTES` default `480`. No refresh tokens (re-login on expiry).
- **Bad username and bad password return the same `401 "invalid credentials"`** — no user enumeration.
- **Frontend token storage:** `localStorage['rag-token']` (consistent with `HistoryService`).
- **The existing 80 backend tests must stay green.** Python: run as `./.venv/Scripts/python.exe -m pytest -q` (venv is in the MAIN repo `C:/Users/abd/Desktop/RAG hybrid Search/.venv`; run with cwd = the worktree root so `import rag` hits worktree source).
- **Frontend tests:** worktrees have no `node_modules` — run `npm ci` in `frontend/` first. Karma via Edge (no Chrome): `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless`. One run at a time; kill zombie headless Edge if the launcher errors.
- **Pinned new deps:** `PyJWT==2.*`, `passlib[bcrypt]==1.7.*`. Verify install on Python 3.14.

---

## File Structure

| Path | Change | Responsibility |
|---|---|---|
| `requirements.txt` | MODIFY | Add `PyJWT==2.*`, `passlib[bcrypt]==1.7.*`. |
| `rag/auth/__init__.py` | NEW | Package marker. |
| `rag/auth/security.py` | NEW | bcrypt hash/verify + JWT create/decode. |
| `rag/auth/hash.py` | NEW | `python -m rag.auth.hash <pw>` CLI → prints a bcrypt hash. |
| `rag/auth/users.py` | NEW | `SeededUser`, `UserStore` (parse seed, authenticate). |
| `rag/config.py` | MODIFY | Add `jwt_secret`, `jwt_expire_minutes`, `users_seed`. |
| `rag/api.py` | MODIFY | `POST /auth/login`, `require_user` dep, protect `/query`. |
| `tests/test_auth_security.py` | NEW | hashing + JWT unit tests. |
| `tests/test_auth_users.py` | NEW | UserStore unit tests. |
| `tests/test_auth_api.py` | NEW | login + protected-query integration tests. |
| `tests/test_api.py` | MODIFY | autouse fixture also overrides `require_user` so existing `/query` tests pass. |
| `frontend/src/app/auth/auth.service.ts` (+ `.spec.ts`) | NEW | login/logout/token/isLoggedIn (localStorage). |
| `frontend/src/app/auth/auth.interceptor.ts` (+ `.spec.ts`) | NEW | attach Bearer; handle 401. |
| `frontend/src/app/auth/auth.guard.ts` (+ `.spec.ts`) | NEW | route guard. |
| `frontend/src/app/login-page/login-page.component.ts/.html/.css` (+ `.spec.ts`) | NEW | login form. |
| `frontend/src/app/app.config.ts` | MODIFY | register interceptor. |
| `frontend/src/app/app.routes.ts` | MODIFY | `/login` route; guard the others. |
| `frontend/src/app/app.component.ts/.html` | MODIFY | logout button; hide tabs on login. |
| `k8s/01-config.yaml` or `rag-secrets`, `.env.example`, `compose.yaml` | MODIFY | seed `RAG_JWT_SECRET` + `RAG_USERS`. |
| `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md` | MODIFY | auth docs. |

**Execution note:** work happens on branch `claude/phase7-auth` (already created off merged `main`) in worktree `happy-ramanujan-bf39f1`.

---

### Task 1: Password hashing + JWT primitives

**Files:**
- Modify: `requirements.txt`
- Create: `rag/auth/__init__.py`, `rag/auth/security.py`, `rag/auth/hash.py`
- Test: `tests/test_auth_security.py`

**Interfaces:**
- Produces: `hash_password(plain: str) -> str`; `verify_password(plain: str, hashed: str) -> bool`; `create_access_token(subject: str, secret: str, expires_minutes: int) -> str`; `decode_access_token(token: str, secret: str) -> dict` (raises `jwt.InvalidTokenError` / `jwt.ExpiredSignatureError` on failure).

- [ ] **Step 1: Add dependencies and install**

Add to `requirements.txt`:
```
PyJWT==2.*
passlib[bcrypt]==1.7.*
```
Run: `./.venv/Scripts/python.exe -m pip install "PyJWT==2.*" "passlib[bcrypt]==1.7.*"`
Expected: installs cleanly on Python 3.14.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_auth_security.py`:
```python
import time
import jwt
import pytest
from rag.auth.security import (
    hash_password, verify_password,
    create_access_token, decode_access_token,
)

SECRET = "test-secret"


def test_hash_then_verify_roundtrip():
    h = hash_password("hunter2")
    assert h != "hunter2"
    assert verify_password("hunter2", h) is True
    assert verify_password("wrong", h) is False


def test_token_roundtrip_carries_subject():
    tok = create_access_token("alice", SECRET, expires_minutes=5)
    claims = decode_access_token(tok, SECRET)
    assert claims["sub"] == "alice"


def test_expired_token_rejected():
    tok = create_access_token("alice", SECRET, expires_minutes=-1)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(tok, SECRET)


def test_wrong_secret_rejected():
    tok = create_access_token("alice", SECRET, expires_minutes=5)
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tok, "other-secret")


def test_tampered_token_rejected():
    tok = create_access_token("alice", SECRET, expires_minutes=5)
    tampered = tok[:-2] + ("aa" if not tok.endswith("aa") else "bb")
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered, SECRET)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_security.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'rag.auth'`.

- [ ] **Step 4: Implement the package**

Create `rag/auth/__init__.py` (empty).

Create `rag/auth/security.py`:
```python
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    return _pwd.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return _pwd.verify(plain, hashed)


def create_access_token(subject: str, secret: str, expires_minutes: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, secret: str) -> dict:
    # raises jwt.ExpiredSignatureError (subclass of InvalidTokenError) on expiry,
    # jwt.InvalidTokenError on bad signature / malformed token.
    return jwt.decode(token, secret, algorithms=["HS256"])
```

Create `rag/auth/hash.py`:
```python
import sys

from rag.auth.security import hash_password


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m rag.auth.hash <password>", file=sys.stderr)
        return 2
    print(hash_password(argv[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_security.py -q`
Expected: PASS (5 passed).

- [ ] **Step 6: Commit**

```bash
git add requirements.txt rag/auth/__init__.py rag/auth/security.py rag/auth/hash.py tests/test_auth_security.py
git commit -m "feat(auth): bcrypt password hashing + PyJWT HS256 tokens + hash CLI"
```

---

### Task 2: Seeded UserStore

**Files:**
- Create: `rag/auth/users.py`
- Test: `tests/test_auth_users.py`

**Interfaces:**
- Consumes: `verify_password` (Task 1).
- Produces: `SeededUser(username: str, password_hash: str)`; `UserStore.from_json(raw: str) -> UserStore`; `UserStore.authenticate(username: str, password: str) -> SeededUser | None`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_auth_users.py`:
```python
import json
import pytest
from rag.auth.security import hash_password
from rag.auth.users import UserStore, SeededUser


def _seed(username="alice", password="hunter2"):
    return json.dumps([{"username": username, "password_hash": hash_password(password)}])


def test_authenticate_valid_credentials_returns_user():
    store = UserStore.from_json(_seed())
    user = store.authenticate("alice", "hunter2")
    assert isinstance(user, SeededUser)
    assert user.username == "alice"


def test_authenticate_wrong_password_returns_none():
    store = UserStore.from_json(_seed())
    assert store.authenticate("alice", "nope") is None


def test_authenticate_unknown_user_returns_none():
    store = UserStore.from_json(_seed())
    assert store.authenticate("bob", "hunter2") is None


def test_empty_seed_has_no_users():
    store = UserStore.from_json("[]")
    assert store.authenticate("alice", "hunter2") is None


def test_malformed_seed_raises():
    with pytest.raises(Exception):
        UserStore.from_json("not json")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_users.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'rag.auth.users'`.

- [ ] **Step 3: Implement UserStore**

Create `rag/auth/users.py`:
```python
import json
from dataclasses import dataclass

from rag.auth.security import verify_password


@dataclass(frozen=True)
class SeededUser:
    username: str
    password_hash: str


class UserStore:
    def __init__(self, users: list[SeededUser]) -> None:
        self._by_name = {u.username: u for u in users}

    @classmethod
    def from_json(cls, raw: str) -> "UserStore":
        data = json.loads(raw or "[]")
        users = [
            SeededUser(username=u["username"], password_hash=u["password_hash"])
            for u in data
        ]
        return cls(users)

    def authenticate(self, username: str, password: str) -> SeededUser | None:
        user = self._by_name.get(username)
        if user is None:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_users.py -q`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add rag/auth/users.py tests/test_auth_users.py
git commit -m "feat(auth): seeded in-memory UserStore with bcrypt authenticate"
```

---

### Task 3: Config + API login route + protect /query

**Files:**
- Modify: `rag/config.py`, `rag/api.py`, `tests/test_api.py`
- Test: `tests/test_auth_api.py`

**Interfaces:**
- Consumes: `create_access_token`, `decode_access_token` (Task 1); `UserStore` (Task 2); `Settings` (config).
- Produces: `get_settings() -> Settings`, `get_user_store() -> UserStore`, `require_user(...) -> str` (importable from `rag.api` for test overrides); `POST /auth/login` → `{access_token, token_type, expires_in}`; `/query` now requires a Bearer token.

- [ ] **Step 1: Add config fields**

In `rag/config.py`, add three fields to the `Settings` dataclass (after `qdrant_url`):
```python
    jwt_secret: str
    jwt_expire_minutes: int
    users_seed: str
```
and to `from_env()` (after the `qdrant_url=` line):
```python
            jwt_secret=os.getenv("RAG_JWT_SECRET", ""),
            jwt_expire_minutes=int(os.getenv("RAG_JWT_EXPIRE_MINUTES", "480")),
            users_seed=os.getenv("RAG_USERS", "[]"),
```

- [ ] **Step 2: Write the failing integration tests**

Create `tests/test_auth_api.py`:
```python
import json
import pytest
from fastapi.testclient import TestClient

from rag.api import app, get_settings, get_user_store
from rag.config import Settings
from rag.auth.security import hash_password
from rag.auth.users import UserStore

SECRET = "test-secret"


@pytest.fixture
def auth_client(monkeypatch):
    """Real login + require_user, with a seeded test user and known secret."""
    settings = Settings(
        groq_api_key="", groq_model="", embedding_model="", chroma_dir="",
        docs_dir="", chunk_size=1, chunk_overlap=0, top_k=1,
        retrieval_backend="chroma", qdrant_url="",
        jwt_secret=SECRET, jwt_expire_minutes=60,
        users_seed=json.dumps([{"username": "alice", "password_hash": hash_password("pw")}]),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_user_store] = lambda: UserStore.from_json(settings.users_seed)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_login_success_returns_bearer_token(auth_client):
    resp = auth_client.post("/auth/login", json={"username": "alice", "password": "pw"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] == 60 * 60


def test_login_bad_password_401(auth_client):
    resp = auth_client.post("/auth/login", json={"username": "alice", "password": "nope"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "invalid credentials"


def test_login_unknown_user_same_401(auth_client):
    resp = auth_client.post("/auth/login", json={"username": "ghost", "password": "pw"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "invalid credentials"


def test_query_without_token_401(auth_client):
    resp = auth_client.post("/query", json={"question": "pto?"})
    assert resp.status_code == 401


def test_query_with_valid_token_not_401(auth_client):
    token = auth_client.post("/auth/login", json={"username": "alice", "password": "pw"}).json()["access_token"]
    resp = auth_client.post("/query", json={"question": "pto?"},
                            headers={"Authorization": f"Bearer {token}"})
    # get_query_service is not overridden here, so it may 500 trying to build real deps —
    # what matters for auth is that it is NOT 401 (the token was accepted).
    assert resp.status_code != 401
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_api.py -q`
Expected: FAIL — `ImportError: cannot import name 'get_settings' from 'rag.api'`.

- [ ] **Step 4: Implement the auth wiring in `rag/api.py`**

Add imports near the top of `rag/api.py`:
```python
import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from rag.auth.security import create_access_token, decode_access_token
from rag.auth.users import UserStore
```
(Merge the `fastapi` import with the existing one — do not duplicate the line.)

After `Instrumentator().instrument(app).expose(app)`, add the composition roots and models:
```python
_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


@lru_cache
def get_user_store() -> UserStore:
    return UserStore.from_json(get_settings().users_seed)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@app.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest,
          settings: Settings = Depends(get_settings),
          users: UserStore = Depends(get_user_store)) -> TokenResponse:
    user = users.authenticate(req.username, req.password)
    if user is None:
        raise HTTPException(status_code=401, detail="invalid credentials")
    token = create_access_token(user.username, settings.jwt_secret, settings.jwt_expire_minutes)
    return TokenResponse(access_token=token, expires_in=settings.jwt_expire_minutes * 60)


def require_user(cred: HTTPAuthorizationCredentials = Depends(_bearer),
                 settings: Settings = Depends(get_settings)) -> str:
    if cred is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        claims = decode_access_token(cred.credentials, settings.jwt_secret)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")
    return claims["sub"]
```

Then add the dependency to the existing `/query` handler signature:
```python
@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest,
          service: QueryService = Depends(get_query_service),
          user: str = Depends(require_user)) -> QueryResponse:
    answer = service.answer(req.question)
    return QueryResponse(answer=answer.text, sources=answer.sources,
                         retrieval_ms=answer.retrieval_ms,
                         generation_ms=answer.generation_ms)
```

- [ ] **Step 5: Keep existing `/query` tests green by overriding `require_user`**

In `tests/test_api.py`, update the import line and the autouse fixture. Change:
```python
from rag.api import app, get_query_service
```
to:
```python
from rag.api import app, get_query_service, require_user
```
and inside the `_override_service` autouse fixture, add this line right after the existing `app.dependency_overrides[get_query_service] = lambda: stub` line (before `yield`):
```python
    app.dependency_overrides[require_user] = lambda: "testuser"
```

- [ ] **Step 6: Run the auth tests, then the whole suite**

Run: `./.venv/Scripts/python.exe -m pytest tests/test_auth_api.py -q`
Expected: PASS (5 passed).

Run: `./.venv/Scripts/python.exe -m pytest -q`
Expected: `95 passed, 2 skipped` (80 prior + 5 security from Task 1 + 5 users from Task 2 + 5 auth_api here). Confirm no regressions: the pre-existing `/query` tests still pass via the `require_user` override.

- [ ] **Step 7: Commit**

```bash
git add rag/config.py rag/api.py tests/test_auth_api.py tests/test_api.py
git commit -m "feat(auth): /auth/login + require_user dependency; protect /query"
```

---

### Task 4: Angular AuthService

**Files:**
- Create: `frontend/src/app/auth/auth.service.ts`, `frontend/src/app/auth/auth.service.spec.ts`

**Interfaces:**
- Produces: `AuthService` with `login(username: string, password: string): Observable<void>`; `logout(): void`; `token(): string | null`; `isLoggedIn(): boolean`. Token stored at `localStorage['rag-token']`.

- [ ] **Step 1: Ensure deps installed (worktree)**

Run: `cd frontend && npm ci`
Expected: installs `node_modules` (worktrees start without it).

- [ ] **Step 2: Write the failing spec**

Create `frontend/src/app/auth/auth.service.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideHttpClient } from '@angular/common/http';
import { AuthService } from './auth.service';

// header.payload.signature with a far-future exp
function tokenWithExp(expSeconds: number): string {
  const payload = btoa(JSON.stringify({ sub: 'alice', exp: expSeconds }));
  return `h.${payload}.s`;
}

describe('AuthService', () => {
  let svc: AuthService;
  let http: HttpTestingController;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [AuthService, provideHttpClient(), provideHttpClientTesting()],
    });
    svc = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('login stores the token', () => {
    svc.login('alice', 'pw').subscribe();
    const req = http.expectOne('/api/auth/login');
    expect(req.request.body).toEqual({ username: 'alice', password: 'pw' });
    req.flush({ access_token: tokenWithExp(9999999999), token_type: 'bearer', expires_in: 3600 });
    expect(svc.token()).toContain('h.');
    expect(svc.isLoggedIn()).toBeTrue();
  });

  it('logout clears the token', () => {
    localStorage.setItem('rag-token', tokenWithExp(9999999999));
    svc.logout();
    expect(svc.token()).toBeNull();
    expect(svc.isLoggedIn()).toBeFalse();
  });

  it('isLoggedIn is false for an expired token', () => {
    localStorage.setItem('rag-token', tokenWithExp(1));
    expect(svc.isLoggedIn()).toBeFalse();
  });
});
```

- [ ] **Step 3: Run the spec to verify it fails**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless --include src/app/auth/auth.service.spec.ts`
Expected: FAIL — cannot find `./auth.service`.

- [ ] **Step 4: Implement AuthService**

Create `frontend/src/app/auth/auth.service.ts`:
```typescript
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { map } from 'rxjs/operators';

interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

const TOKEN_KEY = 'rag-token';

@Injectable({ providedIn: 'root' })
export class AuthService {
  constructor(private http: HttpClient) {}

  login(username: string, password: string): Observable<void> {
    return this.http.post<TokenResponse>('/api/auth/login', { username, password }).pipe(
      map((res) => {
        localStorage.setItem(TOKEN_KEY, res.access_token);
      }),
    );
  }

  logout(): void {
    localStorage.removeItem(TOKEN_KEY);
  }

  token(): string | null {
    return localStorage.getItem(TOKEN_KEY);
  }

  isLoggedIn(): boolean {
    const tok = this.token();
    if (!tok) return false;
    try {
      const payload = JSON.parse(atob(tok.split('.')[1]));
      return typeof payload.exp === 'number' && payload.exp * 1000 > Date.now();
    } catch {
      return false;
    }
  }
}
```

- [ ] **Step 5: Run the spec to verify it passes**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless --include src/app/auth/auth.service.spec.ts`
Expected: PASS (3 specs).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/app/auth/auth.service.ts frontend/src/app/auth/auth.service.spec.ts
git commit -m "feat(ui): AuthService — login/logout/token/isLoggedIn (localStorage, JWT exp)"
```

---

### Task 5: Auth interceptor + route guard + wiring

**Files:**
- Create: `frontend/src/app/auth/auth.interceptor.ts` (+ `.spec.ts`), `frontend/src/app/auth/auth.guard.ts` (+ `.spec.ts`)
- Modify: `frontend/src/app/app.config.ts` (register interceptor only — the `app.routes.ts` wiring is DEFERRED to Task 6; see Step 4)

**Interfaces:**
- Consumes: `AuthService` (Task 4).
- Produces: `authInterceptor: HttpInterceptorFn`; `authGuard: CanActivateFn`.

- [ ] **Step 1: Write the failing specs**

Create `frontend/src/app/auth/auth.interceptor.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router } from '@angular/router';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

describe('authInterceptor', () => {
  let http: HttpClient;
  let ctrl: HttpTestingController;
  let router: { navigate: jasmine.Spy };

  beforeEach(() => {
    localStorage.clear();
    router = { navigate: jasmine.createSpy('navigate') };
    TestBed.configureTestingModule({
      providers: [
        AuthService,
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: Router, useValue: router },
      ],
    });
    http = TestBed.inject(HttpClient);
    ctrl = TestBed.inject(HttpTestingController);
  });

  afterEach(() => ctrl.verify());

  it('attaches the Bearer header when a token exists', () => {
    localStorage.setItem('rag-token', 'abc');
    http.get('/api/query').subscribe();
    const req = ctrl.expectOne('/api/query');
    expect(req.request.headers.get('Authorization')).toBe('Bearer abc');
    req.flush({});
  });

  it('on 401 clears token and redirects to /login', () => {
    localStorage.setItem('rag-token', 'abc');
    http.get('/api/query').subscribe({ error: () => {} });
    ctrl.expectOne('/api/query').flush(null, { status: 401, statusText: 'Unauthorized' });
    expect(localStorage.getItem('rag-token')).toBeNull();
    expect(router.navigate).toHaveBeenCalledWith(['/login']);
  });

  it('does not redirect on a 401 from the login endpoint', () => {
    http.post('/api/auth/login', {}).subscribe({ error: () => {} });
    ctrl.expectOne('/api/auth/login').flush(null, { status: 401, statusText: 'Unauthorized' });
    expect(router.navigate).not.toHaveBeenCalled();
  });
});
```

Create `frontend/src/app/auth/auth.guard.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { authGuard } from './auth.guard';
import { AuthService } from './auth.service';

describe('authGuard', () => {
  let loggedIn: boolean;
  let router: { createUrlTree: jasmine.Spy };

  beforeEach(() => {
    loggedIn = false;
    router = { createUrlTree: jasmine.createSpy('createUrlTree').and.returnValue('URLTREE') };
    TestBed.configureTestingModule({
      providers: [
        { provide: AuthService, useValue: { isLoggedIn: () => loggedIn } },
        { provide: Router, useValue: router },
      ],
    });
  });

  it('allows navigation when logged in', () => {
    loggedIn = true;
    const result = TestBed.runInInjectionContext(() => authGuard({} as any, {} as any));
    expect(result).toBeTrue();
  });

  it('redirects to /login when not logged in', () => {
    const result = TestBed.runInInjectionContext(() => authGuard({} as any, {} as any));
    expect(router.createUrlTree).toHaveBeenCalledWith(['/login']);
    expect(result).toBe('URLTREE' as any);
  });
});
```

- [ ] **Step 2: Run the specs to verify they fail**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless --include "src/app/auth/auth.interceptor.spec.ts" --include "src/app/auth/auth.guard.spec.ts"`
Expected: FAIL — cannot find `./auth.interceptor` / `./auth.guard`.

- [ ] **Step 3: Implement the interceptor and guard**

Create `frontend/src/app/auth/auth.interceptor.ts`:
```typescript
import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { AuthService } from './auth.service';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const token = auth.token();

  const authReq = token
    ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : req;

  return next(authReq).pipe(
    catchError((err) => {
      const isLogin = req.url.includes('/auth/login');
      if (err.status === 401 && !isLogin) {
        auth.logout();
        router.navigate(['/login']);
      }
      return throwError(() => err);
    }),
  );
};
```

Create `frontend/src/app/auth/auth.guard.ts`:
```typescript
import { CanActivateFn, Router } from '@angular/router';
import { inject } from '@angular/core';
import { AuthService } from './auth.service';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.isLoggedIn() ? true : router.createUrlTree(['/login']);
};
```

- [ ] **Step 4: Wire the interceptor and guard**

Replace `frontend/src/app/app.config.ts` with:
```typescript
import { ApplicationConfig, provideZoneChangeDetection } from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideHttpClient, withInterceptors } from '@angular/common/http';

import { routes } from './app.routes';
import { authInterceptor } from './auth/auth.interceptor';

export const appConfig: ApplicationConfig = {
  providers: [
    provideZoneChangeDetection({ eventCoalescing: true }),
    provideRouter(routes),
    provideHttpClient(withInterceptors([authInterceptor])),
  ],
};
```

**Do NOT touch `frontend/src/app/app.routes.ts` in this task — leave it exactly as-is.** Wiring `/login` + the guards into the routes imports `LoginPageComponent` (created in Task 6), and Angular's `tsconfig.spec.json` type-checks ALL `*.spec.ts` (not just the `--include`d ones). So `app.component.spec.ts` → `app.routes.ts` → a not-yet-existing `LoginPageComponent` would break the ENTIRE Karma compile, making Task 5 unverifiable. `authGuard` is defined here but not wired until Task 6. Leaving `app.routes.ts` unchanged keeps this task's tree compiling and its two specs independently green. (This is a fix for a sequencing gap found during execution.)

- [ ] **Step 5: Run the interceptor + guard specs to verify they pass**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless --include "src/app/auth/auth.interceptor.spec.ts" --include "src/app/auth/auth.guard.spec.ts"`
Expected: PASS (5 specs: 3 interceptor + 2 guard).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/app/auth/auth.interceptor.ts frontend/src/app/auth/auth.interceptor.spec.ts frontend/src/app/auth/auth.guard.ts frontend/src/app/auth/auth.guard.spec.ts frontend/src/app/app.config.ts
git commit -m "feat(ui): auth HTTP interceptor + route guard; register interceptor"
```

---

### Task 6: Login page + shell logout

**Files:**
- Create: `frontend/src/app/login-page/login-page.component.ts`, `.html`, `.css`, `.spec.ts`
- Modify: `frontend/src/app/app.routes.ts` (deferred from Task 5), `frontend/src/app/app.component.ts`, `frontend/src/app/app.component.html`

**Interfaces:**
- Consumes: `AuthService` (Task 4), `Router`, `authGuard` (Task 5).
- Produces: `LoginPageComponent`, wired into `app.routes.ts` in Step 3b.

- [ ] **Step 1: Write the failing spec**

Create `frontend/src/app/login-page/login-page.component.spec.ts`:
```typescript
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { LoginPageComponent } from './login-page.component';
import { AuthService } from '../auth/auth.service';

describe('LoginPageComponent', () => {
  let auth: { login: jasmine.Spy };
  let router: { navigate: jasmine.Spy };

  beforeEach(() => {
    auth = { login: jasmine.createSpy('login') };
    router = { navigate: jasmine.createSpy('navigate') };
    TestBed.configureTestingModule({
      imports: [LoginPageComponent],
      providers: [
        { provide: AuthService, useValue: auth },
        { provide: Router, useValue: router },
      ],
    });
  });

  it('navigates to / on successful login', () => {
    auth.login.and.returnValue(of(void 0));
    const cmp = TestBed.createComponent(LoginPageComponent).componentInstance;
    cmp.username = 'alice';
    cmp.password = 'pw';
    cmp.submit();
    expect(auth.login).toHaveBeenCalledWith('alice', 'pw');
    expect(router.navigate).toHaveBeenCalledWith(['/']);
  });

  it('shows an error and stays on 401', () => {
    auth.login.and.returnValue(throwError(() => ({ status: 401 })));
    const cmp = TestBed.createComponent(LoginPageComponent).componentInstance;
    cmp.username = 'alice';
    cmp.password = 'bad';
    cmp.submit();
    expect(cmp.error).toBeTruthy();
    expect(router.navigate).not.toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run the spec to verify it fails**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless --include "src/app/login-page/login-page.component.spec.ts"`
Expected: FAIL — cannot find `./login-page.component`.

- [ ] **Step 3: Implement the login component**

Create `frontend/src/app/login-page/login-page.component.ts`:
```typescript
import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../auth/auth.service';

@Component({
  selector: 'app-login-page',
  standalone: true,
  imports: [FormsModule],
  templateUrl: './login-page.component.html',
  styleUrl: './login-page.component.css',
})
export class LoginPageComponent {
  username = '';
  password = '';
  error = '';

  constructor(private auth: AuthService, private router: Router) {}

  submit(): void {
    this.error = '';
    this.auth.login(this.username, this.password).subscribe({
      next: () => this.router.navigate(['/']),
      error: () => { this.error = 'Invalid username or password.'; },
    });
  }
}
```

Create `frontend/src/app/login-page/login-page.component.html`:
```html
<div class="login-card">
  <h1>Sign in</h1>
  <form (ngSubmit)="submit()">
    <label>
      Username
      <input name="username" [(ngModel)]="username" autocomplete="username" autofocus />
    </label>
    <label>
      Password
      <input name="password" type="password" [(ngModel)]="password" autocomplete="current-password" />
    </label>
    <button type="submit">Sign in</button>
    @if (error) {
      <p class="error" role="alert">{{ error }}</p>
    }
  </form>
</div>
```

Create `frontend/src/app/login-page/login-page.component.css`:
```css
.login-card {
  max-width: 320px;
  margin: 15vh auto;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.login-card form { display: flex; flex-direction: column; gap: 0.75rem; }
.login-card label { display: flex; flex-direction: column; gap: 0.25rem; }
.error { color: #f87171; }
```

- [ ] **Step 3b: Wire `/login` + guards into the routes** (now that `LoginPageComponent` exists — this is the `app.routes.ts` edit deferred from Task 5)

Replace `frontend/src/app/app.routes.ts` with:
```typescript
import { Routes } from '@angular/router';
import { SearchPageComponent } from './search-page/search-page.component';
import { HistoryPageComponent } from './history-page/history-page.component';
import { StatsPageComponent } from './stats-page/stats-page.component';
import { LoginPageComponent } from './login-page/login-page.component';
import { authGuard } from './auth/auth.guard';

export const routes: Routes = [
  { path: 'login', component: LoginPageComponent },
  { path: '', component: SearchPageComponent, canActivate: [authGuard] },
  { path: 'history', component: HistoryPageComponent, canActivate: [authGuard] },
  { path: 'stats', component: StatsPageComponent, canActivate: [authGuard] },
  { path: '**', redirectTo: '' },
];
```

- [ ] **Step 4: Add a logout control to the shell**

Update `frontend/src/app/app.component.ts` to inject `AuthService`/`Router`:
```typescript
import { Component } from '@angular/core';
import { RouterOutlet, RouterLink, RouterLinkActive, Router } from '@angular/router';
import { AuthService } from './auth/auth.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent {
  constructor(public auth: AuthService, private router: Router) {}

  logout(): void {
    this.auth.logout();
    this.router.navigate(['/login']);
  }
}
```

In `frontend/src/app/app.component.html`, wrap the existing tab bar so it only shows when logged in, and add a logout button. Add this guarded block around the existing nav (keep the existing tab links inside the `@if`), and add the logout button in the header:
```html
@if (auth.isLoggedIn()) {
  <button class="logout" type="button" (click)="logout()">Log out</button>
}
```
Place the `@if (auth.isLoggedIn()) { ... }` guard around the existing segmented tab `<nav>` so the Search/History/Stats tabs are hidden on the login screen. Leave `<router-outlet>` unguarded.

- [ ] **Step 5: Run the login spec, then build the whole app**

Run: `cd frontend && CHROME_BIN="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" node node_modules/@angular/cli/bin/ng.js test --watch=false --browsers=ChromeHeadless`
Expected: the full suite PASSES — the prior 20 specs plus the new auth specs (AuthService 3, interceptor 3, guard 2, login 2). No failures.

Run: `cd frontend && node node_modules/@angular/cli/bin/ng.js build`
Expected: production build succeeds (confirms `app.routes.ts`'s `LoginPageComponent` import now resolves and the app compiles).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/app/login-page frontend/src/app/app.routes.ts frontend/src/app/app.component.ts frontend/src/app/app.component.html
git commit -m "feat(ui): login page + routes wiring + shell logout; hide tabs when logged out"
```

---

### Task 7: Deployment seeding + docs

**Files:**
- Modify: `.env.example`, `compose.yaml`, `k8s/01-config.yaml` (or the secret docs), `README.md`, `docs/PRODUCTION.md`, `docs/learning/rag-tutor-brief.md`

**Interfaces:**
- Consumes: everything from Tasks 1–6.
- Produces: documented, deployable auth (seed a user, set the secret).

- [ ] **Step 1: Seed config placeholders**

In `.env.example`, add (with placeholder values and a comment):
```
# Phase 7 auth — set a strong random secret and seed at least one user.
# Generate a password hash: python -m rag.auth.hash <password>
RAG_JWT_SECRET=change-me-to-a-long-random-string
RAG_JWT_EXPIRE_MINUTES=480
RAG_USERS=[{"username":"admin","password_hash":"$2b$12$REPLACE_WITH_A_REAL_BCRYPT_HASH"}]
```

In `compose.yaml`, add `RAG_JWT_SECRET`, `RAG_JWT_EXPIRE_MINUTES`, and `RAG_USERS` to the `api` service `environment:` block (pass-through from the host `.env`, matching how `GROQ_API_KEY` is handled).

- [ ] **Step 2: Document the k8s secret step**

In `README.md` (k8s section) and `docs/PRODUCTION.md`, document that `RAG_JWT_SECRET` and `RAG_USERS` are supplied via the existing `rag-secrets` Secret — i.e. they belong in the `.env` used by:
```bash
kubectl create secret generic rag-secrets -n rag --from-env-file=.env
```
No manifest change is required (the `api` Deployment already does `envFrom: secretRef: rag-secrets`). Note this explicitly so the reader knows to re-create the secret and roll `deployment/rag-api`.

- [ ] **Step 3: README auth section**

Add a "Authentication (Phase 7)" section to `README.md`: seeded users (no signup), how to generate a hash (`python -m rag.auth.hash`), the login flow, that only `/query` is protected (`/health`/`/metrics` open), JWT expiry, and that the token lives in the browser's localStorage. Match existing README heading style.

- [ ] **Step 4: PRODUCTION.md + tutor-brief**

In `docs/PRODUCTION.md`: add/flip the auth row to reflect app-level auth is now in place; list honest gaps (no registration/DB, no refresh tokens, no roles, token in localStorage/XSS, no lockout/rate-limit, Grafana/Prometheus still open). Keep the 🟢/🟡/🔴 convention.

In `docs/learning/rag-tutor-brief.md`: add `✅ Phase 7 DONE — app-level auth (seeded users, stateless JWT, /query protected)` matching the existing phase lines.

- [ ] **Step 5: Full backend suite sanity**

Run: `./.venv/Scripts/python.exe -m pytest -q`
Expected: `95 passed, 2 skipped` (unchanged from Task 3 — docs/config changes don't affect tests).

- [ ] **Step 6: Commit**

```bash
git add .env.example compose.yaml README.md docs/PRODUCTION.md docs/learning/rag-tutor-brief.md
git commit -m "docs+deploy: Phase 7 auth — seed secret/users, README + PRODUCTION + tutor-brief"
```

- [ ] **Step 7: Update harness memory (controller step, not a commit)**

Update `rag-project-state.md` + `MEMORY.md`: Phase 7 auth DONE; next candidates (registration/DB, refresh tokens, ingress/Grafana auth, Qdrant timeout/retry). Done via the memory tools at close-out.

---

## Self-Review

**1. Spec coverage:**
- Seeded users, login-only, no DB → Tasks 2, 3, 7. ✓
- Stateless JWT HS256, shared secret → Tasks 1, 3; config `jwt_secret`. ✓
- Protect `/query` only; `/health`+`/metrics` open → Task 3 (dependency only on `/query`); asserted by `test_query_without_token_401` + existing `/health`/`/metrics` tests staying green. ✓
- bcrypt hashing, seed holds hashes → Tasks 1, 2; `hash.py` CLI → Task 1. ✓
- Expiry default 480, no refresh → config (Task 3), docs (Task 7). ✓
- No user enumeration (same 401) → `test_login_bad_password_401` + `test_login_unknown_user_same_401` (Task 3). ✓
- Frontend AuthService/interceptor/guard/login, localStorage `rag-token` → Tasks 4, 5, 6. ✓
- Interceptor must not redirect-loop on the login 401 → `test does not redirect on a 401 from the login endpoint` (Task 5). ✓
- Deployment via `rag-secrets`, no new components → Task 7. ✓
- Docs (README, PRODUCTION, tutor-brief) → Task 7. ✓
- New deps pinned + Py3.14 check → Task 1. ✓

**2. Placeholder scan:** No TBD/TODO. Every code step contains full code; every doc step names exact content and file. The `.env.example` bcrypt placeholder is intentional (a template value the user replaces), not a plan placeholder.

**3. Type consistency:** `AuthService` methods (`login`/`logout`/`token`/`isLoggedIn`) are consistent across Tasks 4–6. `authInterceptor`/`authGuard` names match between definition (Task 5) and wiring (`app.config.ts`/`app.routes.ts`). Backend `get_settings`/`get_user_store`/`require_user` names are consistent between `api.py` (Task 3 Step 4), the test overrides (Task 3 Step 2/5), and the plan's interface blocks. `TokenResponse` fields (`access_token`/`token_type`/`expires_in`) match the frontend `TokenResponse` interface and the `test_login_success_returns_bearer_token` assertions. localStorage key `rag-token` consistent (Tasks 4, 5). Login endpoint path `/api/auth/login` (frontend) ↔ `/auth/login` (backend, behind the `/api` ingress/proxy rewrite) consistent with how `RagService` calls `/api/query` ↔ backend `/query`.

**Note on test counts:** pre-auth baseline is 80 passed / 2 skipped. Task 1 adds 5 (`test_auth_security.py`), Task 2 adds 5 (`test_auth_users.py`), Task 3 adds 5 (`test_auth_api.py`) → full suite `95 passed, 2 skipped` from Task 3 onward. The invariant that matters most: **zero regressions in the pre-existing 80** (the `/query` tests keep passing via the `require_user` override).

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-10-rag-phase7-auth.md`.
