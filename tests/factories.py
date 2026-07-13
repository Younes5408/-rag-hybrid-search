# Shared builders for test objects. When Settings gains a field, add its
# default here once — direct Settings(...) construction in tests ripples on
# every field add (bit us in Phase 7 Task 3).
from rag.config import Settings

_SETTINGS_DEFAULTS = dict(
    groq_api_key="",
    groq_model="m",
    embedding_model="all-MiniLM-L6-v2",
    chroma_dir=".chroma",
    docs_dir="docs/company",
    chunk_size=600,
    chunk_overlap=100,
    top_k=4,
    retrieval_backend="chroma",
    qdrant_url=":memory:",
    jwt_secret="",
    jwt_expire_minutes=480,
    users_seed="[]",
    enable_docs=False,
)


def make_settings(**over) -> Settings:
    return Settings(**{**_SETTINGS_DEFAULTS, **over})
