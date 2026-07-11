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
