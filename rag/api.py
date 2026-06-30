from functools import lru_cache
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, field_validator

from rag.config import Settings
from rag.pipeline import QueryService
from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex
from rag.embedder import SentenceTransformerEmbedder
from rag.vector_store import ChromaVectorStore
from rag.generator import GroqGenerator
from rag.logging_config import setup_logging

app = FastAPI(title="RAG Hybrid Search")
setup_logging()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)
Instrumentator().instrument(app).expose(app)  # adds GET /metrics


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
    retrieval_ms: float
    generation_ms: float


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
    return QueryResponse(answer=answer.text, sources=answer.sources,
                         retrieval_ms=answer.retrieval_ms,
                         generation_ms=answer.generation_ms)
