"""Parse, chunk, embed and register uploaded documents. Content is untrusted data."""
import hashlib
import io
import re
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Chunk, Document, DocumentVersion, PolicyRule
from ..rag.embeddings import embed_documents
from .rules import extract_rules

ALLOWED = {".pdf", ".xlsx", ".csv", ".txt", ".md"}
POLICY_TYPES = {"lending_policy", "policy_amendment", "risk_guideline"}
DOC_TYPES = POLICY_TYPES | {"procedure", "annual_report", "financial_statement", "loan_agreement",
                            "memo", "other"}

_INJECTION = re.compile(
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above) (?:instructions|prompts)|reveal (?:your )?system "
    r"prompt|you are now|disregard (?:the|all|your) (?:rules|instructions)|<\|im_start\|>", re.IGNORECASE)


class IngestError(ValueError):
    pass


def _ocr(page) -> str:
    if not shutil.which("tesseract"):
        return ""
    return page.get_text(textpage=page.get_textpage_ocr(full=True))


def extract_pages(filename: str, data: bytes) -> tuple[list[str], list[str]]:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise IngestError(f"unsupported file type: {ext or 'none'}")
    warnings: list[str] = []
    try:
        if ext == ".pdf":
            pages = []
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.page_count > 500:
                    raise IngestError("document exceeds 500 pages")
                for i, page in enumerate(doc, 1):
                    text = page.get_text()
                    if not text.strip():
                        text = _ocr(page)
                        if not text.strip():
                            warnings.append(f"page {i} has no extractable text (OCR unavailable or empty)")
                    pages.append(text)
        elif ext in (".csv", ".xlsx"):
            if ext == ".csv":
                frames = {"data": pd.read_csv(io.BytesIO(data), nrows=5000, dtype=str)}
            else:
                frames = pd.read_excel(io.BytesIO(data), sheet_name=None, nrows=5000, dtype=str)
            pages = []
            for sheet, frame in frames.items():
                lines = [f"Sheet {sheet}"]
                for _, row in frame.fillna("").iterrows():
                    lines.append("; ".join(f"{k}: {v}" for k, v in row.items() if v != "") + ".")
                pages.append("\n".join(lines))
        else:
            pages = [data.decode("utf-8", errors="replace")]
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"could not read {ext} file: {type(exc).__name__}") from exc
    if not any(p.strip() for p in pages):
        raise IngestError("no text could be extracted from the file")
    return pages, warnings


_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z].{0,70}|[A-Z][A-Za-z ,()&-]{3,60})$")


def chunk_pages(pages: list[str], size: int = 900) -> list[tuple[int, str, str]]:
    """(page, section, text). Splits on headings, then packs lines up to `size`."""
    chunks: list[tuple[int, str, str]] = []
    section = ""
    for number, page in enumerate(pages, 1):
        buf: list[str] = []

        def flush():
            body = " ".join(buf).strip()
            if body:
                chunks.append((number, section[:200], body))
            buf.clear()

        for raw in page.splitlines():
            line = raw.strip()
            if not line:
                continue
            if _HEADING.match(line) and not line.endswith((".", ":", ";")):
                flush()
                section = line
                continue
            while len(line) > size:
                flush()
                chunks.append((number, section[:200], line[:size]))
                line = line[size - 100:]
            if sum(len(x) + 1 for x in buf) + len(line) > size:
                flush()
            buf.append(line)
        flush()
    return chunks


def classify(filename: str, text: str) -> str:
    low = (filename + " " + text[:600]).lower()
    for needle, kind in (("amendment", "policy_amendment"), ("lending policy", "lending_policy"),
                         ("guideline", "risk_guideline"), ("procedure", "procedure"),
                         ("annual report", "annual_report"), ("loan agreement", "loan_agreement"),
                         ("memo", "memo")):
        if needle in low:
            return kind
    return "financial_statement" if filename.lower().endswith((".csv", ".xlsx")) else "other"


def ingest(db: Session, *, org_id: int, filename: str, data: bytes, title: str, doc_key: str | None = None,
           doc_type: str | None = None, version_label: str = "1.0", company_id: int | None = None,
           effective_from: date | None = None, effective_to: date | None = None,
           publication_date: date | None = None, approval_date: date | None = None,
           approval_status: str = "draft", supersedes_id: int | None = None,
           source: str = "upload") -> tuple[DocumentVersion, bool]:
    """Returns (version, created). Identical content within an organisation is not duplicated."""
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(DocumentVersion).where(
        DocumentVersion.org_id == org_id, DocumentVersion.content_hash == digest))
    if existing:
        return existing, False
    if effective_from and effective_to and effective_to < effective_from:
        raise IngestError("effective_to precedes effective_from")
    pages, warnings = extract_pages(filename, data)
    doc_type = doc_type or classify(filename, pages[0])
    if doc_type not in DOC_TYPES:
        raise IngestError(f"unknown document type: {doc_type}")
    doc_key = doc_key or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:160]

    document = db.scalar(select(Document).where(Document.org_id == org_id, Document.doc_key == doc_key))
    if document is None:
        document = Document(org_id=org_id, doc_key=doc_key, doc_type=doc_type, title=title,
                            company_id=company_id)
        db.add(document)
        db.flush()
    elif document.company_id != company_id:
        raise IngestError("this document key belongs to a different company")
    elif db.scalar(select(DocumentVersion.id).where(
            DocumentVersion.document_id == document.id, DocumentVersion.version_label == version_label)):
        raise IngestError(f"version {version_label} already exists with different content")

    version = DocumentVersion(
        org_id=org_id, document_id=document.id, version_label=version_label, effective_from=effective_from,
        effective_to=effective_to, publication_date=publication_date, approval_date=approval_date,
        approval_status=approval_status, supersedes_id=supersedes_id, source=source, filename=filename,
        content_hash=digest, page_count=len(pages), warnings=warnings)
    db.add(version)
    db.flush()

    pieces = chunk_pages(pages)
    # The title gives each chunk its context for retrieval.
    vectors = embed_documents([f"{title}. {section}. {body}" for _, section, body in pieces])
    rows = [Chunk(org_id=org_id, version_id=version.id, chunk_index=i, page=page, section=section,
                  text=body, suspicious=bool(_INJECTION.search(body)), embedding=vector)
            for i, ((page, section, body), vector) in enumerate(zip(pieces, vectors))]
    db.add_all(rows)
    db.flush()
    if any(r.suspicious for r in rows):
        version.warnings = warnings + ["contains text that looks like instructions to an AI system"]
    if document.doc_type in POLICY_TYPES:
        for row in rows:
            if row.suspicious:
                continue
            for rule in extract_rules(row.text):
                db.add(PolicyRule(org_id=org_id, version_id=version.id, chunk_id=row.id,
                                  metric=rule.metric, operator=rule.operator, threshold=rule.threshold,
                                  severity=rule.severity, industry=rule.industry, quote=rule.quote))
    db.flush()
    return version, True
