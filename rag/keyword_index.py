import re
from rank_bm25 import BM25Okapi
from rag.models import Chunk, RetrievedChunk

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class KeywordIndex:
    """In-memory BM25 sparse index over a fixed list of chunks."""

    def __init__(self, chunks: list[Chunk]):
        self._chunks = list(chunks)
        if self._chunks:
            self._bm25 = BM25Okapi([tokenize(c.text) for c in self._chunks])
        else:
            self._bm25 = None

    def search(self, query: str, k: int) -> list[RetrievedChunk]:
        if not self._chunks:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(
            zip(self._chunks, scores), key=lambda cs: cs[1], reverse=True
        )
        return [RetrievedChunk(chunk=c, score=float(s)) for c, s in ranked[:k]]
