from rag.fusion import reciprocal_rank_fusion


def test_fuses_two_lists_by_rank():
    dense = ["a", "b", "c"]
    sparse = ["b", "c", "d"]
    fused = reciprocal_rank_fusion([dense, sparse], k=60)
    ids = [doc_id for doc_id, _ in fused]
    # "b" is rank2 in dense and rank1 in sparse -> highest combined score
    assert ids[0] == "b"
    assert set(ids) == {"a", "b", "c", "d"}


def test_doc_in_both_lists_outranks_doc_in_one():
    fused = dict(reciprocal_rank_fusion([["x", "y"], ["x", "z"]], k=60))
    assert fused["x"] > fused["y"]
    assert fused["x"] > fused["z"]


def test_empty_input_returns_empty():
    assert reciprocal_rank_fusion([], k=60) == []
    assert reciprocal_rank_fusion([[], []], k=60) == []


def test_scores_sorted_descending():
    fused = reciprocal_rank_fusion([["a", "b", "c"]], k=60)
    scores = [s for _, s in fused]
    assert scores == sorted(scores, reverse=True)
