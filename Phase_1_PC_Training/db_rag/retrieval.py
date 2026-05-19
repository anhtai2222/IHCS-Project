"""
RAG retrieval from the local FAISS index.

Fails gracefully if index is unavailable — advisory output still proceeds.
RAG context cannot modify safety fields in advisory output (per rag_contract.md).
"""

import json
from pathlib import Path

try:
    import numpy as np
    import faiss
    from sentence_transformers import SentenceTransformer
    _FULL_DEPS = True
except ImportError:
    _FULL_DEPS = False

from ._constants import RAG_INDEX_FILE, RAG_META_FILE, RAG_MANIFEST_FILE


class RAGRetriever:
    def __init__(self, index_dir: str, model_name: str = "all-MiniLM-L6-v2"):
        self._index_dir = Path(index_dir)
        self._model_name = model_name
        self._index = None
        self._meta: list[dict] = []
        self._model = None
        self._available = False

    def load(self) -> bool:
        """
        Load index. Returns True if available, False if missing/unavailable.
        Never raises — caller gets graceful degradation.
        """
        try:
            manifest_path = self._index_dir / RAG_MANIFEST_FILE
            if not manifest_path.exists():
                return False

            manifest = json.loads(manifest_path.read_text())
            if manifest.get("status") != "ok":
                return False

            if not _FULL_DEPS:
                return False

            index_path = self._index_dir / RAG_INDEX_FILE
            meta_path = self._index_dir / RAG_META_FILE
            if not index_path.exists() or not meta_path.exists():
                return False

            self._index = faiss.read_index(str(index_path))
            self._meta = []
            with open(meta_path) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self._meta.append(json.loads(line))

            self._model = SentenceTransformer(self._model_name)
            self._available = True
            return True
        except Exception:
            self._available = False
            return False

    @property
    def available(self) -> bool:
        return self._available

    def retrieve(self, query: str, top_k: int = 5) -> list[dict]:
        """
        Return top-k chunks for query.
        Returns empty list if index unavailable.

        Each result: {chunk_id, chunk_type, text_preview, score, signal_names, ...}
        NOTE: results must not be used to override advisory safety fields.
        """
        if not self._available or self._index is None or self._model is None:
            return []

        try:
            q_vec = self._model.encode([query], convert_to_numpy=True).astype("float32")
            faiss.normalize_L2(q_vec)
            scores, indices = self._index.search(q_vec, min(top_k, self._index.ntotal))

            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self._meta):
                    continue
                meta = dict(self._meta[idx])
                meta["score"] = float(score)
                # Enforce invariants on returned chunks
                meta["used_for_training_numeric"] = False
                meta["advisory_only"] = True
                results.append(meta)
            return results
        except Exception:
            return []

    def rag_context_block(self, query: str, top_k: int = 3) -> dict:
        """
        Return a rag_context block suitable for inclusion in advisory JSON.
        Status is always populated regardless of availability.
        """
        if not self._available:
            return {"status": "unavailable", "sources": []}

        results = self.retrieve(query, top_k=top_k)
        sources = [
            {
                "chunk_id": r.get("chunk_id"),
                "chunk_type": r.get("chunk_type"),
                "text_preview": r.get("text_preview", "")[:200],
                "score": r.get("score"),
                "signal_names": r.get("signal_names", []),
                # Safety invariants — cannot be overridden by RAG
                "used_for_training_numeric": False,
                "advisory_only": True,
            }
            for r in results
        ]
        return {"status": "available", "sources": sources}


if __name__ == "__main__":
    import sys
    index_dir = sys.argv[1] if len(sys.argv) > 1 else "knowledge/indexes"
    query = sys.argv[2] if len(sys.argv) > 2 else "motor temperature anomaly"
    retriever = RAGRetriever(index_dir)
    ok = retriever.load()
    if ok:
        results = retriever.retrieve(query)
        for r in results:
            print(f"[{r['score']:.3f}] {r['chunk_type']}: {r.get('text_preview', '')[:100]}")
    else:
        print("RAG index unavailable (this is expected if index has not been built yet)")
