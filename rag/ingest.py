from rag.loader import load_documents
from rag.chunker import Chunker
from rag.embedder import Embedder
from rag.vector_store import VectorStore


def ingest_documents(docs_dir: str, chunker: Chunker, embedder: Embedder,
                     store: VectorStore) -> int:
    all_chunks = []
    for doc in load_documents(docs_dir):
        all_chunks.extend(chunker.split(doc.text, doc.source, doc.title))
    if not all_chunks:
        return 0
    embeddings = embedder.embed([c.text for c in all_chunks])
    store.add(all_chunks, embeddings)
    return len(all_chunks)


def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.factory import make_store

    settings = Settings.from_env()
    chunker = Chunker(settings.chunk_size, settings.chunk_overlap)
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = make_store(settings)
    count = ingest_documents(settings.docs_dir, chunker, embedder, store)
    dest = settings.qdrant_url if settings.retrieval_backend == "qdrant" else settings.chroma_dir
    print(f"Ingested {count} chunks from {settings.docs_dir} into {dest}")


if __name__ == "__main__":
    main()
