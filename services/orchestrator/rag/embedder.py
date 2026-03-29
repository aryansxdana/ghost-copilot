"""
Embedding wrapper for GhostCopilot RAG store.

Uses nomic-embed-text-v1 (384-dim, CPU-friendly, ~20ms per chunk).
Singleton pattern: model is loaded once and reused across all calls.
"""

import logging
from typing import List

import numpy as np

logger = logging.getLogger(__name__)

_EMBED_MODEL_NAME = "nomic-ai/nomic-embed-text-v1"


class Embedder:
    """
    Singleton sentence-transformer wrapper.

    Usage::

        embedder = Embedder()
        vecs = embedder.embed(["text one", "text two"])   # shape (2, 384)
        vec  = embedder.embed_one("text one")             # shape (384,)
    """

    _instance: "Embedder | None" = None
    _model = None

    def __new__(cls) -> "Embedder":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_model()
        return cls._instance

    def _load_model(self) -> None:
        logger.info("Loading embedding model: %s", _EMBED_MODEL_NAME)
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                _EMBED_MODEL_NAME,
                trust_remote_code=True,
            )
            logger.info("Embedding model ready.")
        except Exception as exc:
            logger.error("Failed to load embedding model: %s", exc)
            raise

    def embed(self, texts: List[str]) -> np.ndarray:
        """
        Embed a list of strings.

        Returns:
            float32 array of shape (len(texts), 384), L2-normalised.
        """
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        vecs = self._model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return vecs.astype(np.float32)

    def embed_one(self, text: str) -> np.ndarray:
        """Embed a single string. Returns shape (384,)."""
        return self.embed([text])[0]
