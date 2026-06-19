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
