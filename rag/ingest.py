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
    from rag.vector_store import ChromaVectorStore

    settings = Settings.from_env()
    chunker = Chunker(settings.chunk_size, settings.chunk_overlap)
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    count = ingest_documents(settings.docs_dir, chunker, embedder, store)
    print(f"Ingested {count} chunks from {settings.docs_dir} into {settings.chroma_dir}")


if __name__ == "__main__":
    main()
