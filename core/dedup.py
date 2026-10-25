"""Meaning comparison between topics (works across languages)."""
import numpy as np

_model = None


def embed(cfg: dict, texts: list[str]) -> np.ndarray:
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(cfg["embedding_model"])
    return _model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)


def to_blob(vec: np.ndarray) -> bytes:
    return vec.astype(np.float32).tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


def topic_text(anime: str | None, idea: str, characters: str) -> str:
    """Same anime + same idea = same topic. The anime name is part of the text."""
    return f"{anime or ''}: {idea} ({characters})"


def best_match(vec: np.ndarray, others: list[tuple[str, np.ndarray]]) -> tuple[str | None, float]:
    """Return (label, similarity) of the closest topic in others."""
    if not others:
        return None, 0.0
    mat = np.stack([v for _, v in others])
    sims = mat @ vec
    i = int(np.argmax(sims))
    return others[i][0], float(sims[i])
