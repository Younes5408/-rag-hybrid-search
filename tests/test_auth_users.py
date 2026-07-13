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


def test_unknown_user_still_pays_bcrypt_cost(monkeypatch):
    # anti-enumeration: the unknown-user path must run a dummy verify so its
    # response time matches the known-user path
    calls = []
    monkeypatch.setattr(
        "rag.auth.users.verify_password",
        lambda pw, h: calls.append((pw, h)) or False,
    )
    store = UserStore.from_json(_seed())
    assert store.authenticate("bob", "hunter2") is None
    assert len(calls) == 1


def test_duplicate_usernames_in_seed_rejected():
    seed = json.dumps([
        {"username": "alice", "password_hash": hash_password("a")},
        {"username": "alice", "password_hash": hash_password("b")},
    ])
    with pytest.raises(ValueError, match="alice"):
        UserStore.from_json(seed)
