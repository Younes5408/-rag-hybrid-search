from functools import lru_cache
import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, field_validator

from rag.config import Settings
from rag.pipeline import QueryService
from rag.embedder import SentenceTransformerEmbedder
from rag.factory import make_store, make_hybrid_retriever
from rag.generator import GroqGenerator
from rag.logging_config import setup_logging
from rag.auth.security import create_access_token, decode_access_token
from rag.auth.users import UserStore

def _openapi_kwargs(enable_docs: bool) -> dict:
    # when disabled, null out Swagger (/docs), ReDoc (/redoc) and the OpenAPI schema
    # (/openapi.json) so the public proxy can't serve the API surface
    if enable_docs:
        return {}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}


app = FastAPI(title="RAG Hybrid Search", **_openapi_kwargs(Settings.from_env().enable_docs))
setup_logging()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)
Instrumentator().instrument(app).expose(app)  # adds GET /metrics

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


@lru_cache
def get_user_store() -> UserStore:
    return UserStore.from_json(get_settings().users_seed)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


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
    store = make_store(settings)
    retriever = make_hybrid_retriever(settings, embedder, store)
    generator = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    return QueryService(retriever=retriever, generator=generator)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest,
          settings: Settings = Depends(get_settings),
          users: UserStore = Depends(get_user_store)) -> TokenResponse:
    user = users.authenticate(req.username, req.password)
    if user is None:
        raise HTTPException(status_code=401, detail="invalid credentials")
    token = create_access_token(user.username, settings.jwt_secret, settings.jwt_expire_minutes)
    return TokenResponse(access_token=token, expires_in=settings.jwt_expire_minutes * 60)


def require_user(cred: HTTPAuthorizationCredentials = Depends(_bearer),
                 settings: Settings = Depends(get_settings)) -> str:
    if cred is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        claims = decode_access_token(cred.credentials, settings.jwt_secret)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")
    return claims["sub"]


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest,
          service: QueryService = Depends(get_query_service),
          user: str = Depends(require_user)) -> QueryResponse:
    answer = service.answer(req.question)
    return QueryResponse(answer=answer.text, sources=answer.sources,
                         retrieval_ms=answer.retrieval_ms,
                         generation_ms=answer.generation_ms)
