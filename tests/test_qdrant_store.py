from rag.vector_store import QdrantVectorStore
from rag.sparse import to_sparse
from rag.models import Chunk


def _store():
    # local in-process Qdrant; dim=3 to match the tiny test vectors
    return QdrantVectorStore(url=":memory:", collection="t", dim=3)


CHUNKS = [
    Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
          source="hr.md", title="PTO", chunk_index=0),
    Chunk(id="exp::0", text="Submit expense claims within 30 days.",
          source="exp.md", title="Expenses", chunk_index=0),
    Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
          source="sec.md", title="Security", chunk_index=0),
]
DENSE = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def test_dense_query_roundtrip_and_payload():
    store = _store()
    store.add(CHUNKS, DENSE)
    hits = store.query([1.0, 0.0, 0.0], k=1)
    assert hits[0].chunk.id == "hr::0"
    assert hits[0].chunk.source == "hr.md"
    assert hits[0].chunk.title == "PTO"


def test_all_chunks_roundtrip():
    store = _store()
    store.add(CHUNKS, DENSE)
    got = store.all_chunks()
    assert {c.id for c in got} == {"hr::0", "exp::0", "sec::0"}


def test_add_is_idempotent_by_id():
    store = _store()
    store.add(CHUNKS, DENSE)
    updated = Chunk(id="hr::0", text="PTO is now 25 days.",
                    source="hr.md", title="PTO", chunk_index=0)
    store.add([updated], [[1.0, 0.0, 0.0]])   # same id -> overwrite
    got = store.all_chunks()
    assert len(got) == 3
    assert next(c for c in got if c.id == "hr::0").text == "PTO is now 25 days."


def test_sparse_query_finds_keyword_match():
    store = _store()
    store.add(CHUNKS, DENSE)
    hits = store.query_sparse(to_sparse("passwords"), k=1)
    assert hits[0].chunk.id == "sec::0"


def test_hybrid_query_returns_ranked_chunks():
    store = _store()
    store.add(CHUNKS, DENSE)
    # dense points at hr, sparse points at security -> both should surface
    hits = store.query_hybrid([1.0, 0.0, 0.0], to_sparse("passwords"), k=2, candidate_k=3)
    ids = {h.chunk.id for h in hits}
    assert "sec::0" in ids and "hr::0" in ids
