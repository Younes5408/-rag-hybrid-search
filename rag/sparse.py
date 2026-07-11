import zlib
from collections import Counter
from rag.keyword_index import tokenize


def to_sparse(text: str) -> dict[int, float]:
    """Map text to a sparse vector {term_id: term_frequency} using the same
    stemmed tokenizer as the BM25 path. term_id is crc32(term) (a stable uint32);
    Qdrant applies the IDF weighting server-side (collection.modifier=Idf), so we
    only send term frequencies here."""
    counts = Counter(tokenize(text))
    return {zlib.crc32(term.encode("utf-8")): float(n) for term, n in counts.items()}
