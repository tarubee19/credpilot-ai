"""Who may read which document. Decided from database rows only, never by a model.

A restricted document is readable by administrators of its organisation and the users listed for it.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Chunk, Document, DocumentAccess, DocumentVersion, User


def hidden_document_ids(db: Session, user: User) -> set[int]:
    if user.role == "admin":
        return set()
    granted = select(DocumentAccess.document_id).where(DocumentAccess.user_id == user.id)
    return set(db.scalars(select(Document.id).where(
        Document.org_id == user.org_id, Document.restricted, Document.id.not_in(granted))))


def _referenced(value, chunks: set[int], versions: set[int]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "chunk_id" and isinstance(item, int):
                chunks.add(item)
            elif key == "version_id" and isinstance(item, int):
                versions.add(item)
            else:
                _referenced(item, chunks, versions)
    elif isinstance(value, list):
        for item in value:
            _referenced(item, chunks, versions)


def result_is_visible(db: Session, user: User, result: dict) -> bool:
    """False when a stored answer quotes a document this user may not read."""
    hidden = hidden_document_ids(db, user)
    if not hidden:
        return True
    chunks: set[int] = set()
    versions: set[int] = set()
    _referenced(result, chunks, versions)
    if chunks:
        versions |= set(db.scalars(select(Chunk.version_id).where(Chunk.id.in_(chunks))))
    if not versions:
        return True
    used = set(db.scalars(select(DocumentVersion.document_id).where(DocumentVersion.id.in_(versions))))
    return not used & hidden
