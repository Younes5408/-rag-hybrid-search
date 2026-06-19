def test_fake_embedder_is_deterministic(fake_embedder):
    a = fake_embedder.embed(["hello"])
    b = fake_embedder.embed(["hello"])
    assert a == b
    assert len(a[0]) == fake_embedder.dim


def test_real_embedder_returns_vectors_of_consistent_length():
    # This loads the local model; it is offline after first download.
    from rag.embedder import SentenceTransformerEmbedder
    emb = SentenceTransformerEmbedder("all-MiniLM-L6-v2")
    vecs = emb.embed(["hello world", "another sentence"])
    assert len(vecs) == 2
    assert len(vecs[0]) == len(vecs[1]) > 0
