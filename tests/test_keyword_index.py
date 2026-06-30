from rag.keyword_index import KeywordIndex, tokenize
from rag.models import Chunk


def _chunk(cid, text):
    return Chunk(id=cid, text=text, source=f"{cid}.md", title=cid, chunk_index=0)


def test_tokenize_lowercases_and_splits_on_nonalnum():
    assert tokenize("Hello, World! SEV1-alert") == ["hello", "world", "sev1", "alert"]


def test_tokenize_stems_morphological_variants():
    # singular/plural and verb forms collapse so BM25 matches them
    assert tokenize("password") == tokenize("passwords")
    assert tokenize("device") == tokenize("devices")


def test_search_ranks_exact_keyword_match_first():
    chunks = [
        _chunk("pto", "Employees accrue 20 days of paid time off per year."),
        _chunk("sec", "The password rotation policy requires at least 14 characters."),
        _chunk("exp", "Submit expense claims within 30 days with a receipt."),
    ]
    index = KeywordIndex(chunks)
    # BM25 matches exact tokens (no stemming): the query words appear verbatim in "sec".
    results = index.search("password rotation policy", k=2)
    assert results[0].chunk.id == "sec"
    assert len(results) == 2
    assert results[0].score >= results[1].score


def test_empty_index_returns_empty():
    assert KeywordIndex([]).search("anything", k=3) == []


def test_search_returns_at_most_k():
    chunks = [_chunk(str(i), f"word{i} common") for i in range(5)]
    assert len(KeywordIndex(chunks).search("common", k=2)) == 2
