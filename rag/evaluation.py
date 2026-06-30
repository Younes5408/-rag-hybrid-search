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


def _normalize(text: str) -> str:
    """Collapse all whitespace and lowercase, so line wraps don't affect matching."""
    return " ".join(text.split()).lower()


def span_present(chunk_texts: list[str], answer_span: str) -> bool:
    """True if the answer span appears (whitespace-normalized) in any chunk text.

    This is the chunk-level (passage) signal: doc-level recall says the right
    *file* was retrieved; span recall says the right *passage* was retrieved.
    """
    span = _normalize(answer_span)
    return any(span in _normalize(t) for t in chunk_texts)


def evaluate_retrieval(dataset: list[dict], retrieve_fn, ks: list[int]) -> dict:
    """Average recall@k (doc-level), span-recall@k (chunk-level), and MRR over
    the in-corpus questions, for each k in `ks`.

    retrieve_fn: callable(query) -> list[RetrievedChunk], ranked, len >= max(ks).
    Questions marked expect_refusal are skipped (they have no expected source).
    """
    recall = {k: [] for k in ks}
    span = {k: [] for k in ks}
    rrs = []
    n = 0
    for item in dataset:
        if item.get("expect_refusal"):
            continue
        n += 1
        hits = retrieve_fn(item["question"])
        sources = [rc.chunk.source for rc in hits]
        texts = [rc.chunk.text for rc in hits]
        expected = item["expected_sources"]
        rrs.append(reciprocal_rank(sources, expected))
        for k in ks:
            recall[k].append(recall_at_k(sources, expected, k))
            if item.get("answer_span"):
                span[k].append(1.0 if span_present(texts[:k], item["answer_span"]) else 0.0)

    def avg(xs):
        return sum(xs) / len(xs) if xs else 0.0

    return {
        "n": n,
        "recall": {k: avg(recall[k]) for k in ks},
        "span_recall": {k: avg(span[k]) for k in ks},
        "mrr": avg(rrs),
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

def _build_retrievers(top_k: int):
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.vector_store import ChromaVectorStore
    from rag.retriever import Retriever, HybridRetriever
    from rag.keyword_index import KeywordIndex

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=top_k)
    keyword = KeywordIndex(store.all_chunks())
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=top_k)
    return dense, keyword, hybrid


def main() -> None:
    import os
    ks = [1, 3, 5]
    max_k = max(ks)
    dataset = load_dataset("eval/questions.json")
    dense, keyword, hybrid = _build_retrievers(top_k=max_k)

    modes = {
        "dense": lambda q: dense.retrieve(q, k=max_k),
        "sparse": lambda q: keyword.search(q, max_k),
        "hybrid": lambda q: hybrid.retrieve(q),
    }
    in_corpus = sum(1 for d in dataset if not d.get("expect_refusal"))
    print(f"Retrieval scorecard (n={in_corpus} in-corpus questions)")
    header = f"  {'mode':6s}  " + "  ".join(f"R@{k}" for k in ks) + "  span@3    MRR"
    print(header)
    for name, fn in modes.items():
        r = evaluate_retrieval(dataset, fn, ks)
        recalls = "  ".join(f"{r['recall'][k]:.3f}" for k in ks)
        print(f"  {name:6s}  {recalls}  {r['span_recall'][3]:>6.3f}  {r['mrr']:.3f}")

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
