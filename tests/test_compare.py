from rag.compare import compare_modes
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
from rag.vector_store import InMemoryVectorStore
from rag.models import Chunk


class _QueryStubEmbedder:
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


def _setup():
    a = Chunk(id="A", text="alpha alpha", source="A.md", title="A", chunk_index=0)
    b = Chunk(id="B", text="beta beta", source="B.md", title="B", chunk_index=0)
    c = Chunk(id="C", text="gamma unique", source="C.md", title="C", chunk_index=0)
    store = InMemoryVectorStore()
    store.add([a, b, c], [[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    keyword = KeywordIndex([a, b, c])
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=2,
                             candidate_k=3, rrf_k=60)
    return dense, keyword, hybrid


def test_compare_modes_returns_sources_per_mode():
    dense, keyword, hybrid = _setup()
    result = compare_modes("unique", dense, keyword, hybrid, k=2)
    assert set(result.keys()) == {"dense", "sparse", "hybrid"}
    assert result["dense"] == ["A.md", "B.md"]      # dense misses C
    assert result["sparse"][0] == "C.md"            # sparse finds C first
    assert "C.md" in result["hybrid"]               # hybrid rescues C
