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
