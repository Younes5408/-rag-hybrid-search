from rag.config import Settings
from rag.vector_store import VectorStore, ChromaVectorStore, QdrantVectorStore
from rag.retriever import (Retriever, HybridRetriever, QdrantHybridRetriever,
                           SearchRetriever)
from rag.keyword_index import KeywordIndex


def make_store(settings: Settings) -> VectorStore:
    if settings.retrieval_backend == "qdrant":
        return QdrantVectorStore(url=settings.qdrant_url)
    return ChromaVectorStore(persist_dir=settings.chroma_dir)


def make_hybrid_retriever(settings: Settings, embedder, store) -> SearchRetriever:
    if settings.retrieval_backend == "qdrant":
        # server-side sparse -> no in-memory BM25 index
        return QdrantHybridRetriever(embedder=embedder, store=store, top_k=settings.top_k)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    return HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)
