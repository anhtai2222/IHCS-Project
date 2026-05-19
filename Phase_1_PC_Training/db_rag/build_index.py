"""
Build a local vector index from chunks.jsonl for RAG retrieval.

Uses sentence-transformers for embedding and FAISS for indexing.
Falls back gracefully if these packages are not installed — index building
is optional and Phase 2 advisory output works without it.

Index is saved to knowledge/indexes/ (gitignored).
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

_DEFAULT_MODEL = "all-MiniLM-L6-v2"


def build_index(
    chunks_path: str,
    index_dir: str,
    model_name: str = _DEFAULT_MODEL,
    batch_size: int = 32,
) -> dict:
    """
    Embed chunks and build a FAISS index.

    Returns dict with: chunk_count, index_path, meta_path, status.
    If dependencies are missing, returns status="skipped".
    """
    chunks_path = Path(chunks_path)
    index_dir = Path(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)

    if not chunks_path.exists():
        return {"status": "error", "message": f"chunks.jsonl not found: {chunks_path}"}

    chunks = []
    with open(chunks_path) as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))

    if not chunks:
        return {"status": "error", "message": "No chunks to index"}

    if not _FULL_DEPS:
        # Save a stub manifest so retrieval.py knows the index is missing
        manifest = {
            "status": "skipped_missing_deps",
            "chunk_count": len(chunks),
            "missing": ["faiss-cpu", "sentence-transformers"],
            "message": "Install with: pip install faiss-cpu sentence-transformers",
        }
        (index_dir / RAG_MANIFEST_FILE).write_text(json.dumps(manifest, indent=2))
        return manifest

    print(f"Loading embedding model: {model_name}")
    model = SentenceTransformer(model_name)

    texts = [c["text"] for c in chunks]
    print(f"Embedding {len(texts)} chunks in batches of {batch_size}...")
    embeddings = model.encode(texts, batch_size=batch_size, show_progress_bar=True,
                               convert_to_numpy=True)
    embeddings = embeddings.astype("float32")

    dim = embeddings.shape[1]
    faiss.normalize_L2(embeddings)
    index = faiss.IndexFlatIP(dim)  # Inner product on normalized = cosine similarity
    index.add(embeddings)

    index_path = index_dir / RAG_INDEX_FILE
    meta_path = index_dir / RAG_META_FILE
    manifest_path = index_dir / RAG_MANIFEST_FILE

    faiss.write_index(index, str(index_path))

    # Save chunk metadata (without the full text to keep it compact for lookup)
    with open(meta_path, "w") as f:
        for i, chunk in enumerate(chunks):
            meta = {k: v for k, v in chunk.items() if k != "text"}
            meta["text_preview"] = chunk["text"][:200]
            meta["embedding_index"] = i
            f.write(json.dumps(meta) + "\n")

    manifest = {
        "status": "ok",
        "chunk_count": len(chunks),
        "embedding_model": model_name,
        "embedding_dim": dim,
        "index_type": "IndexFlatIP",
        "index_path": str(index_path),
        "meta_path": str(meta_path),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2))

    print(f"Index built: {len(chunks)} vectors, dim={dim}")
    return manifest


if __name__ == "__main__":
    import sys
    chunks = sys.argv[1] if len(sys.argv) > 1 else "knowledge/processed/chunks.jsonl"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "knowledge/indexes"
    result = build_index(chunks, out_dir)
    print(json.dumps(result, indent=2))
