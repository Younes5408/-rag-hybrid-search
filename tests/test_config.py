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
