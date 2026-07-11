from dataclasses import replace
from rag.config import Settings
from rag.factory import make_store, make_hybrid_retriever
from rag.vector_store import QdrantVectorStore, ChromaVectorStore
from rag.retriever import QdrantHybridRetriever, HybridRetriever


def _settings(**over):
    base = Settings(groq_api_key="", groq_model="m", embedding_model="all-MiniLM-L6-v2",
                    chroma_dir=".chroma", docs_dir="docs/company", chunk_size=600,
                    chunk_overlap=100, top_k=4, retrieval_backend="chroma",
                    qdrant_url=":memory:", jwt_secret="", jwt_expire_minutes=480,
                    users_seed="[]")
    return replace(base, **over)


class _FakeEmbedder:
    def embed(self, texts):
        return [[0.0] * 384 for _ in texts]


def test_make_store_selects_qdrant():
    store = make_store(_settings(retrieval_backend="qdrant"))
    assert isinstance(store, QdrantVectorStore)


def test_make_store_defaults_to_chroma(tmp_path):
    store = make_store(_settings(retrieval_backend="chroma", chroma_dir=str(tmp_path)))
    assert isinstance(store, ChromaVectorStore)


def test_make_hybrid_retriever_qdrant_path():
    s = _settings(retrieval_backend="qdrant")
    store = make_store(s)
    r = make_hybrid_retriever(s, _FakeEmbedder(), store)
    assert isinstance(r, QdrantHybridRetriever)


def test_make_hybrid_retriever_chroma_path(tmp_path):
    s = _settings(retrieval_backend="chroma", chroma_dir=str(tmp_path))
    store = make_store(s)
    r = make_hybrid_retriever(s, _FakeEmbedder(), store)
    assert isinstance(r, HybridRetriever)
