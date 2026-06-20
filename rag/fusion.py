def reciprocal_rank_fusion(
    ranked_lists: list[list[str]], k: int = 60
) -> list[tuple[str, float]]:
    """Combine several ranked lists of document ids into one ranking.

    RRF score for a doc = sum over lists of 1 / (k + rank), with rank starting
    at 1. Using rank position (not raw scores) avoids having to normalize
    incompatible score scales (e.g. cosine similarity vs BM25).
    """
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
