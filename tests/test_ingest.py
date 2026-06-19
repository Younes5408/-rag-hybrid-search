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
