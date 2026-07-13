import pytest
from fastapi.testclient import TestClient

from rag.config import Settings


def test_enable_docs_defaults_false(monkeypatch):
    monkeypatch.delenv("RAG_ENABLE_DOCS", raising=False)
    assert Settings.from_env().enable_docs is False


@pytest.mark.parametrize("val", ["1", "true", "TRUE", "yes", "on"])
def test_enable_docs_parses_truthy(monkeypatch, val):
    monkeypatch.setenv("RAG_ENABLE_DOCS", val)
    assert Settings.from_env().enable_docs is True


def test_openapi_kwargs_disabled_nulls_endpoints():
    from rag.api import _openapi_kwargs
    kw = _openapi_kwargs(False)
    assert kw["docs_url"] is None
    assert kw["redoc_url"] is None
    assert kw["openapi_url"] is None


def test_openapi_kwargs_enabled_uses_fastapi_defaults():
    from rag.api import _openapi_kwargs
    assert _openapi_kwargs(True) == {}


def test_default_app_hides_docs_and_schema():
    # security: the deployed app must not expose Swagger/ReDoc/OpenAPI publicly
    from rag.api import app
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    # /health must stay open (probes, load balancers)
    assert client.get("/health").status_code == 200
