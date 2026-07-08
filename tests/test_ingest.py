from rag.ingest import ingest_documents
from rag.vector_store import InMemoryVectorStore
from rag.chunker import Chunker


def test_ingest_loads_chunks_embeds_and_stores(tmp_path, fake_embedder):
    (tmp_path / "hr.md").write_text("# PTO\n" + "word " * 300, encoding="utf-8")
    store = InMemoryVectorStore()
    count = ingest_documents(
        docs_dir=str(tmp_path),
        chunker=Chunker(chunk_size=200, overlap=40),
        embedder=fake_embedder,
        store=store,
    )
    assert count > 1  # long doc produced multiple chunks
    results = store.query(fake_embedder.embed(["anything"])[0], k=5)
    assert len(results) >= 1
    assert results[0].chunk.source == "hr.md"


def test_ingest_documents_writes_to_qdrant_store(tmp_path, sample_chunks):
    """ingest_documents() is store-agnostic: it must drive a QdrantVectorStore
    through the same VectorStore.add contract as Chroma."""
    import hashlib
    from rag.vector_store import QdrantVectorStore
    from rag.ingest import ingest_documents
    from rag.chunker import Chunker

    # write the sample chunks' text as docs so ingest_documents has a corpus
    for c in sample_chunks:
        (tmp_path / c.source).write_text(c.text, encoding="utf-8")

    class _Emb:
        def embed(self, texts):
            return [[b / 255.0 for b in hashlib.sha256(t.encode()).digest()[:8]]
                    for t in texts]

    store = QdrantVectorStore(url=":memory:", collection="ing", dim=8)
    n = ingest_documents(str(tmp_path), Chunker(600, 100), _Emb(), store)
    assert n >= 3
    assert {c.source for c in store.all_chunks()} == {"hr.md", "exp.md", "sec.md"}
