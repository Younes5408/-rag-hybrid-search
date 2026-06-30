from rag.evaluation import (
    hit_at_k, recall_at_k, reciprocal_rank,
    load_dataset, evaluate_retrieval, span_present,
    citation_correct, answer_refused, evaluate_answers,
)
from rag.models import Chunk, RetrievedChunk, Answer
from rag.generator import REFUSAL


# --- metric primitives ---

def test_hit_at_k_true_when_expected_in_top_k():
    assert hit_at_k(["a.md", "b.md", "c.md"], ["c.md"], k=3) == 1.0
    assert hit_at_k(["a.md", "b.md", "c.md"], ["c.md"], k=2) == 0.0


def test_recall_at_k_fraction_of_expected_found():
    assert recall_at_k(["a.md", "b.md"], ["a.md", "c.md"], k=2) == 0.5
    assert recall_at_k(["a.md", "c.md"], ["a.md", "c.md"], k=2) == 1.0
    assert recall_at_k(["a.md"], [], k=2) == 0.0  # no expected -> 0 by convention


def test_reciprocal_rank_is_one_over_first_relevant_rank():
    assert reciprocal_rank(["a.md", "b.md", "c.md"], ["b.md"]) == 0.5
    assert reciprocal_rank(["a.md", "b.md"], ["a.md"]) == 1.0
    assert reciprocal_rank(["a.md", "b.md"], ["z.md"]) == 0.0


# --- dataset loader + retrieval eval ---

def test_load_dataset_reads_questions(tmp_path):
    import json
    p = tmp_path / "q.json"
    p.write_text(json.dumps([
        {"question": "q1", "expected_sources": ["a.md"]},
        {"question": "q2", "expected_sources": [], "expect_refusal": True},
    ]), encoding="utf-8")
    ds = load_dataset(str(p))
    assert len(ds) == 2
    assert ds[0]["question"] == "q1"
    assert ds[1]["expect_refusal"] is True


def _rc(source):
    return RetrievedChunk(
        chunk=Chunk(id=f"{source}::0", text="t", source=source, title=source,
                    chunk_index=0), score=1.0)


def test_evaluate_retrieval_aggregates_over_in_corpus_questions():
    dataset = [
        {"question": "pto", "expected_sources": ["hr.md"]},
        {"question": "exp", "expected_sources": ["exp.md"]},
        {"question": "off-topic", "expected_sources": [], "expect_refusal": True},
    ]
    # fake retriever: 'pto' -> hr.md first (rank1); 'exp' -> exp.md second (rank2)
    table = {"pto": [_rc("hr.md"), _rc("x.md")],
             "exp": [_rc("y.md"), _rc("exp.md")]}
    result = evaluate_retrieval(dataset, lambda q: table[q], ks=[2])
    assert result["n"] == 2                  # refusal question excluded
    assert result["recall"][2] == 1.0        # both found within k=2
    assert result["mrr"] == 0.75             # (1/1 + 1/2) / 2


def test_span_present_normalizes_whitespace():
    # line wrap in the chunk text must not break matching
    assert span_present(["Passwords rotate\nevery 180 days."], "rotate every 180 days") is True
    assert span_present(["totally unrelated text"], "rotate every 180 days") is False


def test_evaluate_retrieval_span_recall_uses_chunk_text():
    dataset = [{"question": "q", "expected_sources": ["a.md"],
                "answer_span": "the magic phrase"}]

    def retrieve(_q):
        return [RetrievedChunk(
            chunk=Chunk(id="a.md::0", text="prelude THE MAGIC PHRASE epilogue",
                        source="a.md", title="a", chunk_index=0), score=1.0)]

    result = evaluate_retrieval(dataset, retrieve, ks=[1])
    assert result["recall"][1] == 1.0
    assert result["span_recall"][1] == 1.0


# --- answer eval ---

def test_citation_correct_when_expected_source_cited():
    assert citation_correct(["hr.md"], ["hr.md"]) is True
    assert citation_correct(["x.md"], ["hr.md"]) is False
    assert citation_correct([], ["hr.md"]) is False


def test_answer_refused_matches_refusal_string():
    assert answer_refused(REFUSAL) is True
    assert answer_refused("  " + REFUSAL + " ") is True
    assert answer_refused("Here is the answer.") is False


def test_evaluate_answers_scores_citations_and_refusals():
    dataset = [
        {"question": "pto", "expected_sources": ["hr.md"]},
        {"question": "off-topic", "expected_sources": [], "expect_refusal": True},
    ]
    answers = {
        "pto": Answer(text="20 days [1]", sources=["hr.md"]),  # cited right -> correct
        "off-topic": Answer(text=REFUSAL, sources=[]),         # refused -> correct
    }
    result = evaluate_answers(dataset, lambda q: answers[q])
    assert result["n"] == 2
    assert result["accuracy"] == 1.0
