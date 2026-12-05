"""Embedding generation with two backends.

- Gemini mode: real embeddings through the google-genai SDK.
- Demo mode (no GEMINI_API_KEY): deterministic feature-hashing vectors, so that
  pgvector search works offline, for free, and reproducibly.

Both return L2-normalized vectors of ``settings.EMBEDDING_DIM`` dimensions.
"""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from typing import Literal

import numpy as np

from app.core.config import settings
from app.core.errors import EmbeddingError

TaskType = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]

# Gemini accepts at most 100 texts per embed_content request.
GEMINI_BATCH_SIZE = 100

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


# ------------------------------------------------------------------- demo


def _tokenize(text: str) -> list[str]:
    # Lowercase and strip accents so "configuración" matches "configuracion".
    decomposed = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(stripped)


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % dim, 1.0 if (value >> 63) == 0 else -1.0


def demo_embedding(text: str, dim: int | None = None) -> list[float]:
    """Deterministic embedding: signed feature hashing of words and bigrams.

    Texts sharing vocabulary get a high cosine similarity, which is enough for
    a meaningful (lexical) vector search without any external service.
    """
    dim = dim or settings.EMBEDDING_DIM
    tokens = _tokenize(text)
    features = Counter(tokens)
    features.update(f"{a} {b}" for a, b in zip(tokens, tokens[1:]))
    if not features:
        # No word characters at all: still return a stable, non-zero vector.
        features = Counter({f"__raw__:{text}": 1})

    vector = np.zeros(dim, dtype=np.float64)
    for feature, count in features.items():
        index, sign = _hash_feature(feature, dim)
        vector[index] += sign * (1.0 + math.log(count))  # sublinear TF

    norm = float(np.linalg.norm(vector))
    if norm == 0.0:  # every feature cancelled out; practically unreachable
        vector[_hash_feature(text, dim)[0]] = 1.0
        norm = 1.0
    return (vector / norm).tolist()


# ----------------------------------------------------------------- gemini

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


async def _gemini_embeddings(texts: list[str], task_type: TaskType) -> list[list[float]]:
    from google.genai import types

    dim = settings.EMBEDDING_DIM
    config = types.EmbedContentConfig(output_dimensionality=dim, task_type=task_type)
    vectors: list[list[float]] = []

    for offset in range(0, len(texts), GEMINI_BATCH_SIZE):
        batch = texts[offset : offset + GEMINI_BATCH_SIZE]
        try:
            response = await _get_client().aio.models.embed_content(
                model=settings.EMBEDDING_MODEL, contents=batch, config=config
            )
        except Exception as exc:  # noqa: BLE001 - network, auth and quota errors
            raise EmbeddingError(
                f"Gemini embedding request failed: {type(exc).__name__}: {exc}"
            ) from exc

        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise EmbeddingError(
                f"Gemini returned {len(embeddings)} embeddings for {len(batch)} texts."
            )
        for embedding in embeddings:
            values = np.asarray(embedding.values or [], dtype=np.float64)
            if values.shape != (dim,):
                raise EmbeddingError(
                    f"Gemini returned a vector of size {values.size}, expected {dim}."
                )
            # Truncated (output_dimensionality < native size) vectors are not unit length.
            norm = float(np.linalg.norm(values))
            vectors.append((values / norm if norm else values).tolist())

    return vectors


# ----------------------------------------------------------------- public


async def embed_texts(
    texts: list[str], task_type: TaskType = "RETRIEVAL_DOCUMENT"
) -> list[list[float]]:
    """Embed a list of texts with the backend selected by the configuration."""
    if not texts:
        return []
    if settings.is_demo_mode:
        return [demo_embedding(text) for text in texts]
    return await _gemini_embeddings(texts, task_type)


async def embed_query(text: str) -> list[float]:
    return (await embed_texts([text], task_type="RETRIEVAL_QUERY"))[0]
