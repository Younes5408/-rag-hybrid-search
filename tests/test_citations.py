from rag.citations import extract_cited_sources
from rag.models import Chunk, RetrievedChunk


def _rc(source, idx):
    return RetrievedChunk(
        chunk=Chunk(id=f"{source}::{idx}", text="t", source=source,
                    title=source, chunk_index=idx), score=1.0)


def test_extracts_sources_for_markers_present():
    context = [_rc("hr.md", 0), _rc("exp.md", 0), _rc("sec.md", 0)]
    answer = "You get 20 days [1]. Submit expenses within 30 days [2]."
    assert extract_cited_sources(answer, context) == ["hr.md", "exp.md"]


def test_deduplicates_and_ignores_out_of_range_markers():
    context = [_rc("hr.md", 0)]
    answer = "PTO is 20 days [1][1]. Ignore this [5]."
    assert extract_cited_sources(answer, context) == ["hr.md"]


def test_no_markers_returns_empty():
    context = [_rc("hr.md", 0)]
    assert extract_cited_sources("No citation here.", context) == []
