import json

from rag.generator import REFUSAL


# --- retrieval metric primitives (pure, deterministic) ---

def hit_at_k(retrieved_sources: list[str], expected_sources: list[str],
             k: int) -> float:
    """1.0 if any expected source appears in the top-k retrieved, else 0.0."""
    return 1.0 if set(retrieved_sources[:k]) & set(expected_sources) else 0.0


def recall_at_k(retrieved_sources: list[str], expected_sources: list[str],
                k: int) -> float:
    """Fraction of the expected sources that appear in the top-k retrieved."""
    expected = set(expected_sources)
    if not expected:
        return 0.0
    top_k = set(retrieved_sources[:k])
    return len(expected & top_k) / len(expected)


def reciprocal_rank(retrieved_sources: list[str],
                    expected_sources: list[str]) -> float:
    """1 / rank of the first relevant source (rank starts at 1); 0 if none."""
    expected = set(expected_sources)
    for rank, source in enumerate(retrieved_sources, start=1):
        if source in expected:
            return 1.0 / rank
    return 0.0


# --- dataset + retrieval evaluation ---

def load_dataset(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_retrieval(dataset: list[dict], retrieve_fn, k: int) -> dict:
    """Average recall@k and MRR over the in-corpus questions.

    retrieve_fn: callable(query) -> list[RetrievedChunk], already ranked.
    Questions marked expect_refusal are skipped (they have no expected source).
    """
    recalls, rrs = [], []
    for item in dataset:
        if item.get("expect_refusal"):
            continue
        retrieved = [rc.chunk.source for rc in retrieve_fn(item["question"])]
        expected = item["expected_sources"]
        recalls.append(recall_at_k(retrieved, expected, k))
        rrs.append(reciprocal_rank(retrieved, expected))
    n = len(recalls)
    return {
        "n": n,
        "recall_at_k": sum(recalls) / n if n else 0.0,
        "mrr": sum(rrs) / n if n else 0.0,
    }


# --- answer evaluation (heuristic: citation correctness + refusal) ---

def citation_correct(answer_sources: list[str],
                     expected_sources: list[str]) -> bool:
    """True if the answer cited at least one of the expected sources."""
    return bool(set(answer_sources) & set(expected_sources))


def answer_refused(answer_text: str, refusal: str = REFUSAL) -> bool:
    return answer_text.strip() == refusal


def evaluate_answers(dataset: list[dict], answer_fn) -> dict:
    """Score each question: refusal questions must be refused; in-corpus
    questions must cite at least one expected source.

    answer_fn: callable(query) -> Answer(text, sources).
    """
    correct = 0
    for item in dataset:
        answer = answer_fn(item["question"])
        if item.get("expect_refusal"):
            ok = answer_refused(answer.text)
        else:
            ok = citation_correct(answer.sources, item["expected_sources"])
        correct += 1 if ok else 0
    n = len(dataset)
    return {"n": n, "accuracy": correct / n if n else 0.0}
