import pytest
from fastapi.testclient import TestClient
from rag.api import app, get_query_service, require_user
from rag.pipeline import QueryService
from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    def embed(self, texts):
        table = {"pto?": [1.0, 0.0], "Employees accrue 20 days of PTO.": [1.0, 0.0]}
        return [table.get(t, [0.0, 1.0]) for t in texts]


class _NullGenerator:
    """Stand-in so DI never calls real GroqGenerator in tests."""
    def generate(self, question, context):  # pragma: no cover
        raise RuntimeError("should not be called")


def _build_fake_service(generator):
    chunks = [Chunk(id="hr::0", text="Employees accrue 20 days of PTO.",
                    source="hr.md", title="PTO", chunk_index=0)]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)
    return QueryService(retriever=retriever, generator=generator)


@pytest.fixture(autouse=True)
def _override_service():
    """Ensure get_query_service is always overridden so no real deps are loaded."""
    chunks = []
    store = InMemoryVectorStore()
    retriever = Retriever(embedder=StubEmbedder(), store=store, top_k=1)
    stub = QueryService(retriever=retriever, generator=_NullGenerator())
    app.dependency_overrides[get_query_service] = lambda: stub
    app.dependency_overrides[require_user] = lambda: "testuser"
    yield
    app.dependency_overrides.clear()


def test_health_ok():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}


def test_query_returns_answer_and_sources(fake_generator):
    service = _build_fake_service(fake_generator)  # fake_generator from conftest
    app.dependency_overrides[get_query_service] = lambda: service
    client = TestClient(app)
    resp = client.post("/query", json={"question": "pto?"})
    app.dependency_overrides.clear()
    assert resp.status_code == 200
    body = resp.json()
    assert "20 days" in body["answer"]
    assert body["sources"] == ["hr.md"]


def test_query_rejects_empty_question():
    client = TestClient(app)
    resp = client.post("/query", json={"question": "  "})
    assert resp.status_code == 422


def test_metrics_endpoint_exposes_rag_metrics(fake_generator):
    service = _build_fake_service(fake_generator)
    app.dependency_overrides[get_query_service] = lambda: service
    client = TestClient(app)
    client.post("/query", json={"question": "pto?"})
    resp = client.get("/metrics")
    app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert "rag_queries_total" in resp.text


def test_query_response_includes_timings(fake_generator):
    service = _build_fake_service(fake_generator)
    app.dependency_overrides[get_query_service] = lambda: service
    client = TestClient(app)
    body = client.post("/query", json={"question": "pto?"}).json()
    app.dependency_overrides.clear()
    assert "retrieval_ms" in body and "generation_ms" in body


def test_cors_header_present():
    client = TestClient(app)
    resp = client.get("/health", headers={"Origin": "http://localhost:4200"})
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:4200"
