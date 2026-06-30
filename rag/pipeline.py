import time
import logging

from rag.generator import Generator, REFUSAL
from rag.citations import extract_cited_sources
from rag.models import Answer
from rag.retriever import SearchRetriever
from rag.metrics import record_query
from rag.logging_config import log_event

_logger = logging.getLogger("rag.query")


class QueryService:
    def __init__(self, retriever: SearchRetriever, generator: Generator):
        self._retriever = retriever
        self._generator = generator

    def answer(self, question: str) -> Answer:
        t0 = time.perf_counter()
        context = self._retriever.retrieve(question)
        t1 = time.perf_counter()
        text = self._generator.generate(question, context)
        t2 = time.perf_counter()

        sources = extract_cited_sources(text, context)
        retrieval_s, generation_s = t1 - t0, t2 - t1
        refused = text.strip() == REFUSAL

        record_query(retrieval_s, generation_s, refused)
        log_event(_logger, "query_handled", n_sources=len(sources),
                  retrieval_ms=round(retrieval_s * 1000, 2),
                  generation_ms=round(generation_s * 1000, 2), refused=refused)

        return Answer(text=text, sources=sources,
                      retrieval_ms=round(retrieval_s * 1000, 2),
                      generation_ms=round(generation_s * 1000, 2))
