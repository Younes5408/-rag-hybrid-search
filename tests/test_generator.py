from rag.generator import build_prompt, REFUSAL
from rag.models import Chunk, RetrievedChunk


def _rc(source, text, idx=0):
    return RetrievedChunk(
        chunk=Chunk(id=f"{source}::{idx}", text=text, source=source,
                    title=source, chunk_index=idx), score=1.0)


def test_build_prompt_numbers_sources_and_includes_question():
    ctx = [_rc("hr.md", "20 days PTO"), _rc("exp.md", "30 day expenses")]
    prompt = build_prompt("How much PTO?", ctx)
    assert "[1]" in prompt and "20 days PTO" in prompt
    assert "[2]" in prompt and "30 day expenses" in prompt
    assert "How much PTO?" in prompt


def test_build_prompt_instructs_grounding_and_refusal():
    prompt = build_prompt("q", [_rc("a.md", "text")])
    assert REFUSAL in prompt  # the refusal phrase is part of the instruction


def test_fake_generator_refuses_without_context(fake_generator):
    assert fake_generator.generate("q", []) == "I don't have information on that."
