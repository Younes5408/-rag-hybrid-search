from prometheus_client import REGISTRY
from rag.metrics import record_query


def _val(name):
    return REGISTRY.get_sample_value(name) or 0.0


def test_record_query_increments_counters_and_histograms():
    q0 = _val("rag_queries_total")
    r0 = _val("rag_refusals_total")
    rc0 = _val("rag_retrieval_seconds_count")
    gc0 = _val("rag_generation_seconds_count")

    record_query(retrieval_s=0.01, generation_s=0.2, refused=True)

    assert _val("rag_queries_total") == q0 + 1
    assert _val("rag_refusals_total") == r0 + 1
    assert _val("rag_retrieval_seconds_count") == rc0 + 1
    assert _val("rag_generation_seconds_count") == gc0 + 1


def test_record_query_no_refusal_leaves_refusal_counter():
    r0 = _val("rag_refusals_total")
    record_query(retrieval_s=0.01, generation_s=0.1, refused=False)
    assert _val("rag_refusals_total") == r0
