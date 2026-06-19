from rag.retriever import Retriever
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class StubEmbedder:
    """Maps known queries/chunks to fixed vectors so retrieval is deterministic."""
    def embed(self, texts):
        table = {
            "how much pto": [1.0, 0.0, 0.0],
            "Employees accrue 20 days of PTO per year.": [1.0, 0.0, 0.0],
            "Submit expense claims within 30 days.": [0.0, 1.0, 0.0],
        }
        return [table[t] for t in texts]


def test_retriever_returns_top_k_for_query():
    chunks = [
        Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
              source="hr.md", title="PTO", chunk_index=0),
        Chunk(id="exp::0", text="Submit expense claims within 30 days.",
              source="exp.md", title="Expenses", chunk_index=0),
    ]
    embedder = StubEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = Retriever(embedder=embedder, store=store, top_k=1)

    results = retriever.retrieve("how much pto")
    assert len(results) == 1
    assert results[0].chunk.source == "hr.md"
