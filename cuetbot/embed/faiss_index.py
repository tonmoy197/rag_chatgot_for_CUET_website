from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np


@dataclass(frozen=True)
class FaissIndex:
    index: faiss.Index
    dim: int


def create_flat_ip(dim: int) -> FaissIndex:
    return FaissIndex(index=faiss.IndexFlatIP(dim), dim=dim)


def load_or_create(path: Path, dim: int) -> FaissIndex:
    if path.exists():
        idx = faiss.read_index(str(path))
        if idx.d != dim:
            raise RuntimeError(f"FAISS dim mismatch. expected={dim} got={idx.d}")
        return FaissIndex(index=idx, dim=dim)
    return create_flat_ip(dim)


def save(path: Path, fi: FaissIndex) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(fi.index, str(path))


def add_vectors(fi: FaissIndex, vectors: np.ndarray) -> list[int]:
    if vectors.dtype != np.float32:
        vectors = vectors.astype(np.float32)
    start = fi.index.ntotal
    fi.index.add(vectors)
    return list(range(int(start), int(start + vectors.shape[0])))


def search(fi: FaissIndex, query_vec: np.ndarray, top_k: int) -> tuple[list[int], list[float]]:
    if query_vec.ndim == 1:
        query_vec = query_vec.reshape(1, -1)
    scores, ids = fi.index.search(query_vec.astype(np.float32), top_k)
    return [int(x) for x in ids[0] if int(x) >= 0], [float(x) for x in scores[0][: len(ids[0])]]

