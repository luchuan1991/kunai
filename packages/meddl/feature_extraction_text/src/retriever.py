"""
Retrieval module for clinical decision support.
GuidelineRetriever extends MedRetriever for clinical guideline search.
"""

import logging
import os

# Allow importing from medical_qa if available; otherwise inline the base class.
_MEDQA_SRC = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "medical_qa",
    "src",
)

logger = logging.getLogger(__name__)


class MedRetriever:
    """Dense retriever using sentence-transformers + FAISS (base class)."""

    def __init__(
        self,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
        index_path: str | None = None,
        top_k: int = 3,
    ):
        import pickle

        from sentence_transformers import SentenceTransformer

        self.top_k = top_k
        self.index_path = index_path
        self.encoder = SentenceTransformer(embedding_model)
        self.index = None
        self.docs: list[str] = []
        self._pickle = pickle

        if index_path and os.path.exists(index_path + ".faiss"):
            self.load_index(index_path)

    def _encode(self, texts: list[str]):

        return self.encoder.encode(texts, convert_to_numpy=True, show_progress_bar=False)

    def build_index(self, docs: list[str]) -> None:
        import faiss

        self.docs = docs
        logger.info(f"Encoding {len(docs)} documents...")
        embeddings = self._encode(docs).astype("float32")
        dim = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dim)
        faiss.normalize_L2(embeddings)
        self.index.add(embeddings)
        logger.info(f"FAISS index built: {self.index.ntotal} vectors (dim={dim})")
        if self.index_path:
            self.save_index(self.index_path)

    def retrieve(self, query: str, top_k: int | None = None) -> list[str]:
        import faiss

        if self.index is None or len(self.docs) == 0:
            logger.warning("Index empty. Call build_index() first.")
            return []
        k = top_k or self.top_k
        qvec = self._encode([query]).astype("float32")
        faiss.normalize_L2(qvec)
        _, indices = self.index.search(qvec, k)
        return [self.docs[i] for i in indices[0] if i < len(self.docs)]

    def save_index(self, path: str) -> None:
        import faiss

        os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
        faiss.write_index(self.index, path + ".faiss")
        with open(path + ".docs.pkl", "wb") as f:
            self._pickle.dump(self.docs, f)
        logger.info(f"Index saved to {path}")

    def load_index(self, path: str) -> None:
        import faiss

        self.index = faiss.read_index(path + ".faiss")
        with open(path + ".docs.pkl", "rb") as f:
            self.docs = self._pickle.load(f)
        logger.info(f"Index loaded: {self.index.ntotal} vectors, {len(self.docs)} docs")


class GuidelineRetriever(MedRetriever):
    """
    Retriever specialised for clinical guideline documents.
    Extends MedRetriever with guideline-aware loading helpers.
    """

    def __init__(
        self,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
        index_path: str | None = None,
        top_k: int = 3,
    ):
        super().__init__(embedding_model=embedding_model, index_path=index_path, top_k=top_k)

    def build_from_loader(self, guideline_path: str) -> None:
        """Load guidelines using GuidelineLoader and build the index."""
        from .data_loader import GuidelineLoader

        loader = GuidelineLoader()
        docs = loader.load(guideline_path)
        if not docs:
            logger.warning(f"No documents loaded from {guideline_path}")
            return
        self.build_index(docs)

    def retrieve_with_scores(self, query: str, top_k: int | None = None):
        """Return (doc, score) pairs sorted by relevance."""
        import faiss

        if self.index is None:
            return []
        k = top_k or self.top_k
        qvec = self._encode([query]).astype("float32")
        faiss.normalize_L2(qvec)
        scores, indices = self.index.search(qvec, k)
        return [
            (self.docs[i], float(scores[0][rank]))
            for rank, i in enumerate(indices[0])
            if i < len(self.docs)
        ]
