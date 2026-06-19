from rag.embedder import Embedder
from rag.vector_store import VectorStore
from rag.models import RetrievedChunk


class Retriever:
    def __init__(self, embedder: Embedder, store: VectorStore, top_k: int = 4):
        self._embedder = embedder
        self._store = store
        self._top_k = top_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        query_vec = self._embedder.embed([query])[0]
        return self._store.query(query_vec, k=self._top_k)
