from functools import lru_cache
from fastapi import FastAPI, Depends
from pydantic import BaseModel, field_validator

from rag.config import Settings
from rag.pipeline import QueryService
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
from rag.embedder import SentenceTransformerEmbedder
from rag.vector_store import ChromaVectorStore
from rag.generator import GroqGenerator

app = FastAPI(title="RAG Hybrid Search")


class QueryRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("question must not be empty")
        return v.strip()


class QueryResponse(BaseModel):
    answer: str
    sources: list[str]


@lru_cache
def get_query_service() -> QueryService:
    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())  # BM25 index built from stored chunks
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)
    generator = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    return QueryService(retriever=hybrid, generator=generator)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest,
          service: QueryService = Depends(get_query_service)) -> QueryResponse:
    answer = service.answer(req.question)
    return QueryResponse(answer=answer.text, sources=answer.sources)
