from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from openai import OpenAI

from cuetbot.config import get_settings


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: np.ndarray  # shape (n, d), float32


def embed_texts(texts: list[str]) -> EmbeddingResult:
    s = get_settings()
    if not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set (set it in .env).")

    client = OpenAI(api_key=s.openai_api_key)
    resp = client.embeddings.create(model=s.openai_embed_model, input=texts)
    vecs = np.array([d.embedding for d in resp.data], dtype=np.float32)
    # Normalize for cosine similarity (FAISS inner product).
    norms = np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    vecs = vecs / norms
    return EmbeddingResult(vectors=vecs)

