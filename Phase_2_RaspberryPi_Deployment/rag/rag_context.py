"""
Phase 2 RAG context provider.

Wraps the Phase 1 RAG retriever when the index and dependencies are available.
Falls back to status="unavailable" on Raspberry Pi where Phase 1 is not installed.
RAG context is advisory/audit only — it cannot modify safety fields.
"""

from pathlib import Path


class RagContextProvider:
    """
    Loads a FAISS RAG index (built by Phase 1 db_rag/build_index.py)
    and returns context blocks for inclusion in advisory JSON.

    Fails gracefully: if the index, dependencies, or Phase 1 code are
    unavailable, all calls return status="unavailable".
    """

    def __init__(self, index_dir: str, model_name: str = "all-MiniLM-L6-v2"):
        self._index_dir = index_dir
        self._model_name = model_name
        self._retriever = None

    def load(self) -> bool:
        """
        Load the RAG index. Returns True if available.
        Never raises — advisory output proceeds without RAG if unavailable.
        """
        try:
            from Phase_1_PC_Training.db_rag.retrieval import RAGRetriever
            self._retriever = RAGRetriever(self._index_dir, self._model_name)
            return self._retriever.load()
        except Exception:
            self._retriever = None
            return False

    @property
    def available(self) -> bool:
        return self._retriever is not None and self._retriever.available

    def get_rag_context(self, query: str, top_k: int = 3) -> dict:
        """
        Return a rag_context block for inclusion in advisory JSON.

        Result always has status and sources keys.
        Sources enforce: used_for_training_numeric=False, advisory_only=True.
        """
        if not self.available:
            return {"status": "unavailable", "sources": []}
        return self._retriever.rag_context_block(query, top_k=top_k)


def load_from_artifact(artifact_dir: str, index_dir: str | None = None) -> RagContextProvider:
    """
    Create a RagContextProvider from a deployed artifact directory.

    index_dir defaults to knowledge/indexes/ relative to artifact_dir's grandparent,
    matching the Phase 1 build layout. Pass index_dir explicitly if deployed elsewhere.
    """
    if index_dir is None:
        index_dir = str(Path(artifact_dir).parent.parent / "knowledge" / "indexes")
    provider = RagContextProvider(index_dir)
    provider.load()
    return provider


if __name__ == "__main__":
    import sys
    index = sys.argv[1] if len(sys.argv) > 1 else "knowledge/indexes"
    query = sys.argv[2] if len(sys.argv) > 2 else "motor temperature anomaly"
    provider = RagContextProvider(index)
    ok = provider.load()
    if ok:
        ctx = provider.get_rag_context(query)
        import json
        print(json.dumps(ctx, indent=2))
    else:
        print("RAG index unavailable (expected if not yet built or on Raspberry Pi)")
