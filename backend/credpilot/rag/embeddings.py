"""Embedding and reranking providers.

`hash` is a deterministic feature-hashing embedding (lexical, no semantics) used
offline and in tests. `fastembed` runs real local models.
"""
import hashlib
import math
import re
from functools import lru_cache

from ..config import get_settings
from ..models import EMBEDDING_DIM
from .terms import variants

STOP = frozenset(["s",  # left over from a possessive
                  "a", "an", "and", "are", "as", "at", "be", "been", "by", "can", "did", "do", "does", "for", "from", "had", "has", "have", "how", "in", "is", "it", "its", "may", "must", "no", "not", "of", "on", "or", "our", "shall", "should", "than", "that", "the", "their", "there", "this", "to", "was", "were", "what", "when", "which", "who", "will", "with", "would", "you", "your", "we", "about", "any", "all", "after", "before", "during", "into", "over", "under", "me", "my", "tell", "give", "show", "please", "policy", "company", "document"])


def tokens(text: str) -> list[str]:
    out = []
    for t in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower()):
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOP]


def _hash_embed(text: str) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    toks = content_tokens(text) or tokens(text) or ["empty"]
    for feat in toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]:
        h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")
        vec[h % EMBEDDING_DIM] += 1.0 if h >> 63 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cache() -> str:
    return str(get_settings().var_dir / "models")


@lru_cache
def _embed_model():
    from fastembed import TextEmbedding

    return TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=_cache())


@lru_cache
def _rerank_model():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2", cache_dir=_cache())


def embed_documents(texts: list[str]) -> list[list[float]]:
    if get_settings().embedding_provider == "fastembed":
        return [v.tolist() for v in _embed_model().embed(texts)]
    return [_hash_embed(t) for t in texts]


def embed_query(text: str) -> list[float]:
    if get_settings().embedding_provider == "fastembed":
        return next(iter(_embed_model().query_embed(text))).tolist()
    return _hash_embed(text)


def rerank(query: str, passages: list[str]) -> list[float]:
    """Relevance in [0, 1]. Used for ordering and abstention, not as a probability."""
    if not passages:
        return []
    if get_settings().reranker == "fastembed":
        return [1 / (1 + math.exp(-s)) for s in _rerank_model().rerank(query, passages)]
    q = set(content_tokens(query))
    if not q:
        return [0.0] * len(passages)
    forms = {t: variants(t) for t in q}
    wanted = set().union(*forms.values())
    scores = []
    for p in passages:
        toks = content_tokens(p)
        found = set(toks)
        coverage = sum(bool(forms[t] & found) for t in q) / len(q)
        density = sum(t in wanted for t in toks) / (len(toks) + 10)
        scores.append(round(0.85 * coverage + 0.15 * min(1.0, density * 3), 6))
    return scores
