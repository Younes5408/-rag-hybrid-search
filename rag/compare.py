from rag.retriever import Retriever, HybridRetriever
from rag.keyword_index import KeywordIndex


def compare_modes(query: str, dense: Retriever, keyword: KeywordIndex,
                  hybrid: HybridRetriever, k: int = 4) -> dict[str, list[str]]:
    """Return the top-k source filenames each retrieval mode produces."""
    return {
        "dense": [rc.chunk.source for rc in dense.retrieve(query, k=k)],
        "sparse": [rc.chunk.source for rc in keyword.search(query, k=k)],
        "hybrid": [rc.chunk.source for rc in hybrid.retrieve(query)],
    }


def main() -> None:
    from rag.config import Settings
    from rag.embedder import SentenceTransformerEmbedder
    from rag.vector_store import ChromaVectorStore

    settings = Settings.from_env()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    store = ChromaVectorStore(persist_dir=settings.chroma_dir)
    dense = Retriever(embedder=embedder, store=store, top_k=settings.top_k)
    keyword = KeywordIndex(store.all_chunks())
    hybrid = HybridRetriever(dense=dense, keyword=keyword, top_k=settings.top_k)

    questions = [
        "How many PTO days do employees get?",
        "What is the password rotation policy?",
        "What does SEV1 mean?",
        "How long is the probation period?",
        "What is the meal allowance when traveling internationally?",
    ]
    for q in questions:
        modes = compare_modes(q, dense, keyword, hybrid, k=settings.top_k)
        print(f"\nQ: {q}")
        for mode in ("dense", "sparse", "hybrid"):
            print(f"  {mode:6s}: {modes[mode]}")


if __name__ == "__main__":
    main()
