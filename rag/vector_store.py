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
