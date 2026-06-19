from rag.models import Chunk, RetrievedChunk, Answer


def test_chunk_holds_text_and_metadata():
    c = Chunk(id="onboarding.md::0", text="hello", source="onboarding.md",
              title="Onboarding", chunk_index=0)
    assert c.id == "onboarding.md::0"
    assert c.chunk_index == 0


def test_retrieved_chunk_pairs_chunk_with_score():
    c = Chunk(id="a::0", text="x", source="a", title="A", chunk_index=0)
    rc = RetrievedChunk(chunk=c, score=0.9)
    assert rc.score == 0.9
    assert rc.chunk.text == "x"


def test_answer_holds_text_and_sources():
    a = Answer(text="The answer is 20 days.", sources=["hr_pto_policy.md"])
    assert "20 days" in a.text
    assert a.sources == ["hr_pto_policy.md"]
