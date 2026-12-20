import hashlib
import re

import numpy as np

from . import config


class FakeEmbedder:
    """Deterministic bag-of-words hashing. For tests only."""

    dim = 128

    def _enc(self, texts):
        m = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"\w+", t.lower()):
                m[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1
        return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)

    def docs(self, texts):
        return self._enc(texts)

    def query(self, text):
        return self._enc([text])[0]


class SentenceEmbedder:
    def __init__(self, name):
        from sentence_transformers import SentenceTransformer

        self.model, self.e5 = SentenceTransformer(name), "e5" in name.lower()

    def _enc(self, texts, prefix):
        return self.model.encode([prefix + t for t in texts] if self.e5 else texts, normalize_embeddings=True, batch_size=16).astype(
            np.float32
        )

    def docs(self, texts):
        return self._enc(texts, "passage: ")

    def query(self, text):
        return self._enc([text], "query: ")[0]


def get_embedder(name=None):
    name = name or config.EMBED_MODEL
    return FakeEmbedder() if name == "fake" else SentenceEmbedder(name)
