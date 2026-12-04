"""Semantic search over the local index, with filters by category (legal / models / current)."""
import json

import numpy as np

from config import EMBED_MODEL, INDEX_DIR


class Retriever:
    def __init__(self, index_dir=INDEX_DIR):
        if not (index_dir / "vectors.npy").exists():
            raise FileNotFoundError("No index found. Run:  python -m rag.ingest")
        from sentence_transformers import SentenceTransformer

        self.vectors = np.load(index_dir / "vectors.npy")
        self.chunks = json.loads((index_dir / "chunks.json").read_text(encoding="utf-8"))
        self.sections = json.loads((index_dir / "sections.json").read_text(encoding="utf-8"))
        self.model = SentenceTransformer(EMBED_MODEL)

    def search(self, query: str, k: int = 5, categories=None, exclude_source=None) -> list[dict]:
        q = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ q  # cosine similarity (vectors are normalised)
        results = []
        for i in np.argsort(-scores):
            c = self.chunks[i]
            if categories and c["category"] not in categories:
                continue
            if exclude_source and c["source"] == exclude_source:
                continue
            results.append({**c, "score": float(scores[i])})
            if len(results) == k:
                break
        return results

    def section(self, section_id: str) -> dict:
        return self.sections[section_id]
