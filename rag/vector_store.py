import math
from typing import Protocol
from rag.models import Chunk, RetrievedChunk


class VectorStore(Protocol):
    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        """Add or update chunks by id (idempotent: re-adding an id overwrites)."""
        ...

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        ...

    def all_chunks(self) -> list[Chunk]:
        ...


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class InMemoryVectorStore:
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._embeddings: list[list[float]] = []

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        # upsert by id: re-adding an existing id replaces it (idempotent ingest)
        for chunk, embedding in zip(chunks, embeddings):
            for i, existing in enumerate(self._chunks):
                if existing.id == chunk.id:
                    self._chunks[i] = chunk
                    self._embeddings[i] = embedding
                    break
            else:
                self._chunks.append(chunk)
                self._embeddings.append(embedding)

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        scored = [
            RetrievedChunk(chunk=c, score=_cosine(embedding, e))
            for c, e in zip(self._chunks, self._embeddings)
        ]
        scored.sort(key=lambda rc: rc.score, reverse=True)
        return scored[:k]

    def all_chunks(self) -> list[Chunk]:
        return list(self._chunks)


class ChromaVectorStore:
    def __init__(self, persist_dir: str, collection: str = "docs"):
        import chromadb
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=collection, metadata={"hnsw:space": "cosine"})

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        # upsert (not add) so re-ingesting the same ids overwrites instead of
        # erroring/duplicating — makes ingestion idempotent.
        self._collection.upsert(
            ids=[c.id for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=[{"source": c.source, "title": c.title,
                        "chunk_index": c.chunk_index} for c in chunks],
        )

    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        res = self._collection.query(query_embeddings=[embedding], n_results=k)
        ids = res["ids"][0]
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]
        out: list[RetrievedChunk] = []
        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            chunk = Chunk(id=cid, text=doc, source=meta["source"],
                          title=meta["title"], chunk_index=meta["chunk_index"])
            # chroma returns cosine distance; convert to similarity score
            out.append(RetrievedChunk(chunk=chunk, score=1.0 - dist))
        return out

    def all_chunks(self) -> list[Chunk]:
        res = self._collection.get()
        out: list[Chunk] = []
        for cid, doc, meta in zip(res["ids"], res["documents"], res["metadatas"]):
            out.append(Chunk(id=cid, text=doc, source=meta["source"],
                             title=meta["title"], chunk_index=meta["chunk_index"]))
        return out


class QdrantVectorStore:
    """Qdrant-backed store: one collection with a named `dense` vector and a
    named `sparse` vector (modifier=Idf). Server-side RRF fusion via the Query API.
    Point ids are uuid5(chunk.id) because Qdrant requires int/UUID ids; the real
    chunk id and fields live in the payload."""

    _DENSE = "dense"
    _SPARSE = "sparse"

    def __init__(self, url: str = "http://localhost:6333",
                 collection: str = "docs", dim: int = 384):
        from qdrant_client import QdrantClient, models
        self._models = models
        # ":memory:" selects qdrant-client's in-process local mode (tests).
        self._client = (QdrantClient(location=":memory:") if url == ":memory:"
                        else QdrantClient(url=url))
        self._collection = collection
        if not self._client.collection_exists(collection):
            self._client.create_collection(
                collection_name=collection,
                vectors_config={self._DENSE: models.VectorParams(
                    size=dim, distance=models.Distance.COSINE)},
                sparse_vectors_config={self._SPARSE: models.SparseVectorParams(
                    modifier=models.Modifier.IDF)},
            )

    # ---- helpers ----
    def _point_id(self, chunk_id: str) -> str:
        import uuid
        return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))

    def _sparse(self, sparse: dict[int, float]):
        return self._models.SparseVector(
            indices=list(sparse.keys()), values=list(sparse.values()))

    def _to_retrieved(self, points) -> list["RetrievedChunk"]:
        out = []
        for p in points:
            pl = p.payload
            chunk = Chunk(id=pl["chunk_id"], text=pl["text"], source=pl["source"],
                          title=pl["title"], chunk_index=pl["chunk_index"])
            out.append(RetrievedChunk(chunk=chunk, score=float(p.score)))
        return out

    # ---- writes ----
    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        from rag.sparse import to_sparse
        points = []
        for chunk, dense in zip(chunks, embeddings):
            points.append(self._models.PointStruct(
                id=self._point_id(chunk.id),
                vector={self._DENSE: dense, self._SPARSE: self._sparse(to_sparse(chunk.text))},
                payload={"chunk_id": chunk.id, "text": chunk.text, "source": chunk.source,
                         "title": chunk.title, "chunk_index": chunk.chunk_index},
            ))
        self._client.upsert(self._collection, points=points)

    # ---- reads ----
    def query(self, embedding: list[float], k: int) -> list[RetrievedChunk]:
        res = self._client.query_points(
            self._collection, query=embedding, using=self._DENSE,
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def query_sparse(self, sparse: dict[int, float], k: int) -> list[RetrievedChunk]:
        res = self._client.query_points(
            self._collection, query=self._sparse(sparse), using=self._SPARSE,
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def query_hybrid(self, embedding: list[float], sparse: dict[int, float],
                     k: int, candidate_k: int = 20) -> list[RetrievedChunk]:
        m = self._models
        res = self._client.query_points(
            self._collection,
            prefetch=[
                m.Prefetch(query=embedding, using=self._DENSE, limit=candidate_k),
                m.Prefetch(query=self._sparse(sparse), using=self._SPARSE, limit=candidate_k),
            ],
            query=m.FusionQuery(fusion=m.Fusion.RRF),
            limit=k, with_payload=True)
        return self._to_retrieved(res.points)

    def all_chunks(self) -> list[Chunk]:
        # single-page scroll (no pagination): fine for this corpus; a >10k-chunk corpus
        # would need to follow the returned next-page offset. Only the chroma path builds
        # a KeywordIndex from this; the qdrant serving path never calls all_chunks().
        points, _ = self._client.scroll(
            self._collection, limit=10_000, with_payload=True, with_vectors=False)
        return [Chunk(id=p.payload["chunk_id"], text=p.payload["text"],
                      source=p.payload["source"], title=p.payload["title"],
                      chunk_index=p.payload["chunk_index"]) for p in points]
