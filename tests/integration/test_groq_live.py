import os
import pytest
from rag.config import Settings
from rag.generator import GroqGenerator
from rag.models import Chunk, RetrievedChunk

pytestmark = pytest.mark.live

RUN = os.getenv("RUN_GROQ_LIVE") == "1"


@pytest.mark.skipif(not RUN, reason="set RUN_GROQ_LIVE=1 to run the real Groq call")
def test_groq_generates_grounded_answer():
    settings = Settings.from_env()
    gen = GroqGenerator(api_key=settings.groq_api_key, model=settings.groq_model)
    ctx = [RetrievedChunk(
        chunk=Chunk(id="hr::0", text="Employees accrue 20 days of PTO per year.",
                    source="hr.md", title="PTO", chunk_index=0), score=1.0)]
    answer = gen.generate("How many PTO days do employees get?", ctx)
    assert "20" in answer
