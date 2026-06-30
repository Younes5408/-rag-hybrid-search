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


# --- scorecard entrypoint ---

def _build_retrievers():
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.vector_store import ChromaVectorStore
    from rag.retriever import Retriever, HybridRetriever
    from rag.keyword_index import KeywordIndex

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)
    return dense, keyword, hybrid, settings.top_k


def main() -> None:
    import os
    dataset = load_dataset("eval/questions.json")
    dense, keyword, hybrid, k = _build_retrievers()

    modes = {
        "dense": lambda q: dense.retrieve(q, k=k),
        "sparse": lambda q: keyword.search(q, k),
        "hybrid": lambda q: hybrid.retrieve(q),
    }
    in_corpus = sum(1 for d in dataset if not d.get("expect_refusal"))
    print(f"Retrieval scorecard (k={k}, n={in_corpus} in-corpus questions)")
    print(f"  {'mode':6s}  {'recall@k':>9s}  {'MRR':>6s}")
    for name, fn in modes.items():
        r = evaluate_retrieval(dataset, fn, k)
        print(f"  {name:6s}  {r['recall_at_k']:>9.3f}  {r['mrr']:>6.3f}")

    if os.getenv("RUN_GROQ_LIVE") == "1":
        from rag.config import Settings
        from rag.generator import GroqGenerator
        from rag.pipeline import QueryService
        settings = Settings.from_env()
        service = QueryService(
            retriever=hybrid,
            generator=GroqGenerator(api_key=settings.groq_api_key,
                                    model=settings.groq_model))
        a = evaluate_answers(dataset, lambda q: service.answer(q))
        print(f"\nAnswer eval (hybrid + live Groq): "
              f"accuracy {a['accuracy']:.3f} over {a['n']} questions")
    else:
        print("\n(Set RUN_GROQ_LIVE=1 to also run answer-quality eval against Groq.)")


if __name__ == "__main__":
    main()
