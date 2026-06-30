from prometheus_client import Counter, Histogram

QUERIES = Counter("rag_queries_total", "Total /query requests handled")
REFUSALS = Counter("rag_refusals_total", "Queries answered with the refusal")
RETRIEVAL_SECONDS = Histogram("rag_retrieval_seconds", "Retrieval stage duration (s)")
GENERATION_SECONDS = Histogram("rag_generation_seconds", "Generation stage duration (s)")


def record_query(retrieval_s: float, generation_s: float, refused: bool) -> None:
    QUERIES.inc()
    if refused:
        REFUSALS.inc()
    RETRIEVAL_SECONDS.observe(retrieval_s)
    GENERATION_SECONDS.observe(generation_s)
