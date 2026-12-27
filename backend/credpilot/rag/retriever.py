"""Hybrid retrieval: pgvector + BM25, fused by reciprocal rank, then reranked."""
from dataclasses import asdict, dataclass
from datetime import date

from rank_bm25 import BM25Okapi
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Chunk, Document, DocumentVersion
from .embeddings import content_tokens, embed_query, rerank
from .terms import expand

POOL = 30
RRF_K = 60
# Below this reranker score nothing is considered to answer the query.
MIN_SCORE = {"lexical": 0.30, "fastembed": 0.02}


@dataclass
class Hit:
    chunk_id: int
    version_id: int
    doc_key: str
    doc_type: str
    title: str
    version: str
    page: int
    section: str
    text: str
    score: float
    approval_status: str
    effective_from: str | None
    effective_to: str | None
    suspicious: bool

    def to_dict(self) -> dict:
        return asdict(self)


def candidates(db: Session, org_id: int, *, company_id: int | None = None,
               doc_types: list[str] | None = None, version_ids: list[int] | None = None,
               as_of: date | None = None, approved_only: bool = True,
               hidden_documents: list[int] | None = None):
    stmt = (select(Chunk, DocumentVersion, Document)
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(Chunk.org_id == org_id))
    if hidden_documents:  # documents the asking user may not read
        stmt = stmt.where(Document.id.not_in(hidden_documents))
    if company_id is not None:  # that company's documents plus organisation-wide ones
        stmt = stmt.where(or_(Document.company_id == company_id, Document.company_id.is_(None)))
    if doc_types:
        stmt = stmt.where(Document.doc_type.in_(doc_types))
    if version_ids is not None:
        stmt = stmt.where(DocumentVersion.id.in_(version_ids))
    if approved_only:
        stmt = stmt.where(DocumentVersion.approval_status == "approved")
    if as_of:
        stmt = stmt.where(or_(DocumentVersion.effective_from.is_(None),
                              DocumentVersion.effective_from <= as_of),
                          or_(DocumentVersion.effective_to.is_(None),
                              DocumentVersion.effective_to >= as_of))
    return stmt


def keyword_ranking(query: str, ids: list, texts: list[str]) -> list:
    """Ids ordered by BM25, omitting those sharing no term with the query."""
    bm25 = BM25Okapi([content_tokens(t) or ["-"] for t in texts]).get_scores(content_tokens(expand(query)) or ["-"])
    return [i for s, i in sorted(zip(bm25, ids), key=lambda p: (-p[0], p[1])) if s > 0][:POOL]


def fuse(*rankings: list) -> dict:
    """Reciprocal rank fusion."""
    fused: dict = {}
    for ranking in rankings:
        for rank, ident in enumerate(ranking):
            fused[ident] = fused.get(ident, 0.0) + 1.0 / (RRF_K + rank + 1)
    return fused


MODES = ("bm25", "vector", "hybrid", "hybrid_rerank")


def search(db: Session, org_id: int, query: str, k: int | None = None, *, mode: str = "hybrid_rerank",
           **filters) -> list[Hit]:
    """`mode` exists to compare retrieval configurations; production uses the default, hybrid_rerank."""
    if mode not in MODES:
        raise ValueError(f"unknown retrieval mode {mode!r}")
    settings = get_settings()
    k = k or settings.retrieval_top_k
    base = candidates(db, org_id, **filters)
    rows = {c.id: (c, v, d) for c, v, d in db.execute(base).all()}
    if not rows:
        return []
    ids = list(rows)
    vector_ids: list = []
    keyword_ids: list = []
    if mode != "bm25":
        qvec = embed_query(query)
        vector_ids = [r[0].id for r in db.execute(
            base.order_by(Chunk.embedding.cosine_distance(qvec)).limit(POOL)).all()]
    if mode != "vector":
        keyword_ids = keyword_ranking(
            query, ids, [f"{rows[i][2].title} {rows[i][0].section} {rows[i][0].text}" for i in ids])
    if mode in ("bm25", "vector"):  # a single ranking; the score is its reciprocal rank
        ranking = keyword_ids if mode == "bm25" else vector_ids
        order = [(i, 1.0 / (n + 1)) for n, i in enumerate(ranking)][:k]
    else:
        fused = fuse(vector_ids, keyword_ids)
        pool = sorted(fused, key=lambda i: (-fused[i], i))[:POOL]
        if mode == "hybrid":
            order = [(i, fused[i]) for i in pool][:k]
        else:
            passages = [f"{rows[i][2].title}. {rows[i][0].section}. {rows[i][0].text}" for i in pool]
            scores = rerank(query, passages)
            order = sorted(zip(pool, scores), key=lambda p: (-p[1], -fused[p[0]], p[0]))[:k]
    hits = []
    for cid, score in order:
        c, v, d = rows[cid]
        hits.append(Hit(c.id, v.id, d.doc_key, d.doc_type, d.title, v.version_label, c.page, c.section,
                        c.text, float(score), v.approval_status,
                        v.effective_from.isoformat() if v.effective_from else None,
                        v.effective_to.isoformat() if v.effective_to else None, c.suspicious))
    return hits


def relevant(hits: list[Hit]) -> list[Hit]:
    """Hits strong enough to answer from. Flagged injection text is never used."""
    floor = MIN_SCORE[get_settings().reranker]
    return [h for h in hits if h.score >= floor and not h.suspicious]
