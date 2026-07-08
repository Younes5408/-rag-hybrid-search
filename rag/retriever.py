from typing import Protocol, runtime_checkable

from rag.embedder import Embedder
from rag.vector_store import VectorStore
from rag.keyword_index import KeywordIndex
from rag.fusion import reciprocal_rank_fusion
from rag.models import Chunk, RetrievedChunk


@runtime_checkable
class SearchRetriever(Protocol):
    """Anything that turns a query into ranked chunks.

    This is the seam that keeps retrieval swappable: the dense `Retriever`, the
    `HybridRetriever`, and a future server-side `QdrantHybridRetriever` all
    satisfy it, so `QueryService`/the API never change when we swap the engine.
    """

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        ...


class Retriever:
    """Dense (vector) retrieval."""

    def __init__(self, embedder: Embedder, store: VectorStore, top_k: int = 4):
        self._embedder = embedder
        self._store = store
        self._top_k = top_k

    def retrieve(self, query: str, k: int | None = None) -> list[RetrievedChunk]:
        query_vec = self._embedder.embed([query])[0]
        return self._store.query(query_vec, k=k if k is not None else self._top_k)


class HybridRetriever:
    """Runs dense + sparse retrieval and fuses them with Reciprocal Rank Fusion."""

    def __init__(self, dense: Retriever, keyword: KeywordIndex, top_k: int = 4,
                 candidate_k: int = 20, rrf_k: int = 60):
        self._dense = dense
        self._keyword = keyword
        self._top_k = top_k
        self._candidate_k = candidate_k
        self._rrf_k = rrf_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        dense_hits = self._dense.retrieve(query, k=self._candidate_k)
        sparse_hits = self._keyword.search(query, k=self._candidate_k)

        by_id: dict[str, Chunk] = {}
        for rc in [*dense_hits, *sparse_hits]:
            by_id.setdefault(rc.chunk.id, rc.chunk)

        dense_ids = [rc.chunk.id for rc in dense_hits]
        sparse_ids = [rc.chunk.id for rc in sparse_hits]
        fused = reciprocal_rank_fusion([dense_ids, sparse_ids], k=self._rrf_k)

        return [RetrievedChunk(chunk=by_id[doc_id], score=score)
                for doc_id, score in fused[:self._top_k]]


class QdrantHybridRetriever:
    """Server-side hybrid: embeds the query (dense) + tokenizes it (sparse) and
    lets Qdrant fuse them with RRF. Holds no index -> the api pod is stateless."""

    def __init__(self, embedder, store, top_k: int = 4, candidate_k: int = 20):
        self._embedder = embedder
        self._store = store
        self._top_k = top_k
        self._candidate_k = candidate_k

    def retrieve(self, query: str) -> list[RetrievedChunk]:
        from rag.sparse import to_sparse
        dense_vec = self._embedder.embed([query])[0]
        return self._store.query_hybrid(
            dense_vec, to_sparse(query), k=self._top_k, candidate_k=self._candidate_k)
