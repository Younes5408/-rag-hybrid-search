import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    embedding_model: str
    chroma_dir: str
    docs_dir: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    retrieval_backend: str
    qdrant_url: str
    jwt_secret: str
    jwt_expire_minutes: int
    users_seed: str
    enable_docs: bool

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            groq_api_key=os.getenv("GROQ_API_KEY", ""),
            groq_model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
            chroma_dir=os.getenv("CHROMA_DIR", ".chroma"),
            docs_dir=os.getenv("DOCS_DIR", "docs/company"),
            chunk_size=int(os.getenv("CHUNK_SIZE", "600")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "100")),
            top_k=int(os.getenv("TOP_K", "4")),
            retrieval_backend=os.getenv("RETRIEVAL_BACKEND", "chroma"),
            qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
            jwt_secret=os.getenv("RAG_JWT_SECRET", ""),
            jwt_expire_minutes=int(os.getenv("RAG_JWT_EXPIRE_MINUTES", "480")),
            users_seed=os.getenv("RAG_USERS", "[]"),
            # Swagger/ReDoc/OpenAPI are off by default (they leak the full API surface
            # through the public proxy); opt in for direct-pod debugging.
            enable_docs=os.getenv("RAG_ENABLE_DOCS", "").strip().lower() in ("1", "true", "yes", "on"),
        )
