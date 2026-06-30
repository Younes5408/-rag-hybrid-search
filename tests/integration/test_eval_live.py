import os
import pytest
from rag.config import Settings
from rag.evaluation import load_dataset, evaluate_answers
from rag.embedder import SentenceTransformerEmbedder
from rag.vector_store import ChromaVectorStore
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
from rag.generator import GroqGenerator
from rag.pipeline import QueryService

pytestmark = pytest.mark.live


@pytest.mark.skipif(os.getenv("RUN_GROQ_LIVE") != "1",
                    reason="set RUN_GROQ_LIVE=1 to run the live answer eval")
def test_answer_eval_accuracy_is_reasonable():
    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    hybrid = HybridRetriever(dense=dense,
                             keyword=KeywordIndex(store.all_chunks()),
                             top_k=settings.top_k)
    service = QueryService(retriever=hybrid,
                           generator=GroqGenerator(api_key=settings.groq_api_key,
                                                   model=settings.groq_model))
    # small subset to respect free-tier quota
    dataset = load_dataset("eval/questions.json")[:8]
    result = evaluate_answers(dataset, lambda q: service.answer(q))
    assert result["accuracy"] >= 0.5
