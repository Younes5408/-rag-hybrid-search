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


from rag.retriever import HybridRetriever, SearchRetriever
from rag.keyword_index import KeywordIndex


class _QueryStubEmbedder:
    """Embeds any query as the vector [1, 0] (matches chunk A in the hybrid test)."""
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


def test_dense_retriever_accepts_optional_k():
    chunks = [Chunk(id=str(i), text="t", source="s", title="s", chunk_index=i)
              for i in range(5)]
    store = InMemoryVectorStore()
    store.add(chunks, [[1.0, 0.0] for _ in chunks])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    assert len(dense.retrieve("q")) == 2          # default top_k
    assert len(dense.retrieve("q", k=4)) == 4     # override


def test_hybrid_rescues_sparse_only_match():
    a = Chunk(id="A", text="alpha alpha", source="A.md", title="A", chunk_index=0)
    b = Chunk(id="B", text="beta beta", source="B.md", title="B", chunk_index=0)
    c = Chunk(id="C", text="gamma unique", source="C.md", title="C", chunk_index=0)

    store = InMemoryVectorStore()
    # dense ranking for query vector [1,0]: A (1.0) > B (0.6) > C (0.0)
    store.add([a, b, c], [[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    keyword = KeywordIndex([a, b, c])

    # dense-only top-2 would be {A, B}; sparse puts C first (only doc with 'unique')
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=2,
                             candidate_k=3, rrf_k=60)
    ids = {rc.chunk.id for rc in hybrid.retrieve("unique")}
    assert ids == {"A", "C"}  # C rescued by sparse, A kept from dense


def test_dense_and_hybrid_satisfy_search_retriever_protocol():
    store = InMemoryVectorStore()
    dense = Retriever(embedder=_QueryStubEmbedder(), store=store, top_k=2)
    hybrid = HybridRetriever(dense=dense, keyword=KeywordIndex([]), top_k=2)
    # The seam that keeps the Qdrant swap drop-in: both are SearchRetrievers.
    assert isinstance(dense, SearchRetriever)
    assert isinstance(hybrid, SearchRetriever)


from rag.retriever import QdrantHybridRetriever
from rag.vector_store import QdrantVectorStore
from rag.models import Chunk as _Chunk


class _ThreeDimEmbedder:
    """query 'pto' -> hr vector; anything else -> zero-ish."""
    def embed(self, texts):
        return [[1.0, 0.0, 0.0] if "pto" in t.lower() else [0.0, 0.0, 0.1]
                for t in texts]


def test_qdrant_hybrid_retriever_is_search_retriever_and_retrieves():
    store = QdrantVectorStore(url=":memory:", collection="r", dim=3)
    chunks = [
        _Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
               source="hr.md", title="PTO", chunk_index=0),
        _Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
               source="sec.md", title="Security", chunk_index=0),
    ]
    store.add(chunks, [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    r = QdrantHybridRetriever(embedder=_ThreeDimEmbedder(), store=store,
                              top_k=2, candidate_k=2)
    assert isinstance(r, SearchRetriever)
    hits = r.retrieve("pto")               # dense favors hr
    assert hits[0].chunk.source == "hr.md"
