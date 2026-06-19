import hashlib
import pytest
from rag.models import Chunk


class FakeEmbedder:
    """Deterministic, offline embedder for tests. Maps text -> a small vector
    derived from a hash so identical text yields identical vectors and similar
    text is not required to be similar (tests use exact-match retrieval)."""
    dim = 8

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for t in texts:
            h = hashlib.sha256(t.encode("utf-8")).digest()
            vectors.append([b / 255.0 for b in h[: self.dim]])
        return vectors


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


@pytest.fixture
def sample_chunks():
    return [
        Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
              source="hr.md", title="PTO", chunk_index=0),
        Chunk(id="exp::0", text="Submit expense claims within 30 days.",
              source="exp.md", title="Expenses", chunk_index=0),
        Chunk(id="sec::0", text="Passwords must be at least 14 characters.",
              source="sec.md", title="Security", chunk_index=0),
    ]


class FakeGenerator:
    """Offline generator. Echoes the first context item with a [1] citation, or
    refuses if there is no context."""
    def generate(self, question: str, context) -> str:
        if not context:
            return "I don't have information on that."
        return f"Based on the docs: {context[0].chunk.text} [1]"


@pytest.fixture
def fake_generator():
    return FakeGenerator()
