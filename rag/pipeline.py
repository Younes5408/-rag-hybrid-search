from rag.retriever import SearchRetriever
from rag.generator import Generator
from rag.citations import extract_cited_sources
from rag.models import Answer


class QueryService:
    def __init__(self, retriever: SearchRetriever, generator: Generator):
        self._retriever = retriever
        self._generator = generator

    def answer(self, question: str) -> Answer:
        context = self._retriever.retrieve(question)
        text = self._generator.generate(question, context)
        sources = extract_cited_sources(text, context)
        return Answer(text=text, sources=sources)
