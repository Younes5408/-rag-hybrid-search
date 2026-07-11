import os
from rag.config import Settings


def test_settings_reads_environment(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("CHUNK_SIZE", "500")
    s = Settings.from_env()
    assert s.groq_api_key == "test-key"
    assert s.chunk_size == 500
    assert s.top_k == 4  # default applied when env var absent


def test_settings_defaults(monkeypatch):
    monkeypatch.delenv("CHUNK_SIZE", raising=False)
    s = Settings.from_env()
    assert s.chunk_size == 600
    assert s.embedding_model == "all-MiniLM-L6-v2"


def test_settings_backend_defaults(monkeypatch):
    monkeypatch.delenv("RETRIEVAL_BACKEND", raising=False)
    monkeypatch.delenv("QDRANT_URL", raising=False)
    s = Settings.from_env()
    assert s.retrieval_backend == "chroma"
    assert s.qdrant_url == "http://localhost:6333"


def test_settings_backend_from_env(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_BACKEND", "qdrant")
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    s = Settings.from_env()
    assert s.retrieval_backend == "qdrant"
    assert s.qdrant_url == "http://qdrant:6333"
