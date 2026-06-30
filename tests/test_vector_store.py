from rag.vector_store import InMemoryVectorStore


def test_in_memory_returns_most_similar_first(sample_chunks):
    store = InMemoryVectorStore()
    embeddings = [
        [1.0, 0.0, 0.0],   # hr
        [0.0, 1.0, 0.0],   # exp
        [0.0, 0.0, 1.0],   # sec
    ]
    store.add(sample_chunks, embeddings)
    results = store.query([0.9, 0.1, 0.0], k=2)
    assert results[0].chunk.id == "hr::0"
    assert len(results) == 2
    assert results[0].score >= results[1].score


def test_query_on_empty_store_returns_empty():
    store = InMemoryVectorStore()
    assert store.query([1.0, 0.0, 0.0], k=3) == []


def test_chroma_store_roundtrip(tmp_path, sample_chunks):
    from rag.vector_store import ChromaVectorStore
    store = ChromaVectorStore(persist_dir=str(tmp_path), collection="test")
    embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    store.add(sample_chunks, embeddings)
    results = store.query([1.0, 0.0, 0.0], k=1)
    assert results[0].chunk.id == "hr::0"
    assert results[0].chunk.source == "hr.md"


def test_in_memory_all_chunks_returns_added_chunks(sample_chunks):
    store = InMemoryVectorStore()
    store.add(sample_chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}


def test_chroma_all_chunks_roundtrip(tmp_path, sample_chunks):
    from rag.vector_store import ChromaVectorStore
    store = ChromaVectorStore(persist_dir=str(tmp_path), collection="allchunks")
    store.add(sample_chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}
    hr = next(c for c in got if c.id == "hr::0")
    assert hr.source == "hr.md"
    assert hr.title == "PTO"


def test_in_memory_add_is_idempotent_by_id():
    from rag.models import Chunk
    store = InMemoryVectorStore()
    v1 = Chunk(id="x::0", text="first", source="x.md", title="X", chunk_index=0)
    v2 = Chunk(id="x::0", text="updated", source="x.md", title="X", chunk_index=0)
    store.add([v1], [[1.0, 0.0]])
    store.add([v2], [[0.0, 1.0]])  # same id -> replace, not duplicate
    chunks = store.all_chunks()
    assert len(chunks) == 1
    assert chunks[0].text == "updated"


def test_chroma_add_is_idempotent_by_id(tmp_path):
    from rag.vector_store import ChromaVectorStore
    from rag.models import Chunk
    store = ChromaVectorStore(persist_dir=str(tmp_path), collection="idem")
    v1 = Chunk(id="x::0", text="first", source="x.md", title="X", chunk_index=0)
    v2 = Chunk(id="x::0", text="updated", source="x.md", title="X", chunk_index=0)
    store.add([v1], [[1.0, 0.0, 0.0]])
    store.add([v2], [[0.0, 1.0, 0.0]])  # re-ingest same id
    chunks = store.all_chunks()
    assert len(chunks) == 1
    assert chunks[0].text == "updated"
