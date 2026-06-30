from rag.pipeline import QueryService
from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    def embed(self, texts):
        table = {
            "pto?": [1.0, 0.0],
            "Employees accrue 20 days of PTO.": [1.0, 0.0],
        }
        return [table[t] for t in texts]


def _build_service(generator):
    chunks = [Chunk(id="hr::0", text="Employees accrue 20 days of PTO.",
                    source="hr.md", title="PTO", chunk_index=0)]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)
    return QueryService(retriever=retriever, generator=generator)


def test_answer_includes_text_and_sources(fake_generator):
    service = _build_service(fake_generator)
    answer = service.answer("pto?")
    assert "20 days" in answer.text
    assert answer.sources == ["hr.md"]  # FakeGenerator cites [1] -> hr.md


def test_answer_has_timings_and_records_metric(fake_generator):
    from prometheus_client import REGISTRY
    before = REGISTRY.get_sample_value("rag_queries_total") or 0.0
    service = _build_service(fake_generator)
    answer = service.answer("pto?")
    assert answer.retrieval_ms >= 0.0
    assert answer.generation_ms >= 0.0
    after = REGISTRY.get_sample_value("rag_queries_total") or 0.0
    assert after == before + 1
