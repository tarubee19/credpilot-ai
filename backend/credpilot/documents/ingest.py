"""Parse, chunk, embed and register uploaded documents. Content is untrusted data."""
import hashlib
import io
import re
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Chunk, Document, DocumentVersion, PolicyRule
from ..rag.embeddings import embed_documents
from . import ocr
from .layout import Box, group_rows, statement_figures
from .rules import extract_rules

ALLOWED = {".pdf", ".xlsx", ".csv", ".txt", ".md"}
POLICY_TYPES = {"lending_policy", "policy_amendment", "risk_guideline"}
DOC_TYPES = POLICY_TYPES | {"procedure", "annual_report", "financial_statement", "loan_agreement",
                            "memo", "other"}

_INJECTION = re.compile(
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above) (?:instructions|prompts)|reveal (?:your )?system "
    r"prompt|you are now|disregard (?:the|all|your) (?:rules|instructions)|<\|im_start\|>", re.IGNORECASE)


MAX_OCR_PAGES = 20  # OCR runs inside the upload request, at several seconds a page
MAX_EXPANDED_BYTES = 100 * 1024 * 1024


class IngestError(ValueError):
    pass


@dataclass
class Extracted:
    pages: list[str]
    warnings: list[str]
    meta: dict  # per-page method and confidence, plus figures read from tables


def _image_share(page) -> float:
    """Fraction of the page covered by its largest image."""
    area = abs(page.rect.width * page.rect.height) or 1.0
    return max((abs(pymupdf.Rect(i["bbox"]) & page.rect) / area for i in page.get_image_info()), default=0.0)


def _check_content(ext: str, data: bytes) -> None:
    """The content must match the extension, and archives must not expand without limit."""
    if not data:
        raise IngestError("the file is empty")
    if ext == ".pdf" and b"%PDF-" not in data[:1024]:
        raise IngestError("the file is not a PDF")
    if ext == ".xlsx":
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise IngestError("the file is not an XLSX workbook")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_EXPANDED_BYTES:
                raise IngestError("the workbook expands to more than the allowed size")
    if ext in (".csv", ".txt", ".md") and b"\x00" in data[:8192]:
        raise IngestError("the file looks binary, not text")


def _read_pdf(data: bytes) -> Extracted:
    pages: list[str] = []
    warnings: list[str] = []
    meta: dict = {"pages": [], "figures": []}
    scanned = 0
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise IngestError("the PDF is password protected")
        if doc.page_count > 500:
            raise IngestError("document exceeds 500 pages")
        for number, page in enumerate(doc, 1):
            text = page.get_text()
            info = {"page": number, "method": "text", "confidence": 1.0}
            rows = None
            digital = len(text.strip())
            if digital < 20 or (digital < 200 and _image_share(page) > 0.5):
                if _image_share(page) == 0 and digital:
                    pass  # a short digital page
                elif not get_settings().ocr_enabled or not ocr.available():
                    info = {"page": number, "method": "none", "confidence": 0.0}
                    warnings.append(f"page {number} looks scanned and OCR is not available")
                elif scanned >= MAX_OCR_PAGES:
                    info = {"page": number, "method": "none", "confidence": 0.0}
                    warnings.append(f"page {number} not read: more than {MAX_OCR_PAGES} scanned pages")
                else:
                    scanned += 1
                    read = ocr.read_page(page)
                    info = {"page": number, "method": "ocr", "confidence": read.confidence,
                            "rotation": read.rotation, "dropped_lines": read.dropped_lines}
                    text = (text.strip() + "\n" + read.text).strip()
                    rows = read.text.splitlines()
                    if not read.text.strip():
                        warnings.append(f"page {number} has no readable text")
                    elif read.confidence < ocr.LOW_CONFIDENCE:
                        warnings.append(f"page {number}: low OCR confidence {read.confidence:.2f}; "
                                        "check it against the original")
            if rows is None:
                rows = group_rows([Box(w[0], w[1], w[2], w[3], w[4]) for w in page.get_text("words")])
            figures, unit = statement_figures(rows)
            meta["figures"] += [{**f, "page": number, "unit": unit, "method": info["method"],
                                 "confidence": info["confidence"]} for f in figures]
            meta["pages"].append(info)
            pages.append(text)
    if scanned:
        warnings.append(f"{scanned} page(s) were read with OCR; verify figures and thresholds against "
                        "the original before approving")
    return Extracted(pages, warnings, meta)


def extract(filename: str, data: bytes) -> Extracted:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise IngestError(f"unsupported file type: {ext or 'none'}")
    _check_content(ext, data)
    try:
        if ext == ".pdf":
            result = _read_pdf(data)
        else:
            if ext in (".csv", ".xlsx"):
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
            result = Extracted(pages, [], {})
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"could not read {ext} file: {type(exc).__name__}") from exc
    if not any(p.strip() for p in result.pages):
        raise IngestError("no text could be extracted from the file")
    return result


def extract_pages(filename: str, data: bytes) -> tuple[list[str], list[str]]:
    result = extract(filename, data)
    return result.pages, result.warnings


def store_original(org_id: int, digest: str, filename: str, data: bytes) -> str:
    """Keep the uploaded bytes under a name derived from their hash, never from user input."""
    relative = f"documents/{int(org_id)}/{digest}{Path(filename).suffix.lower()}"
    path = get_settings().var_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # A name of its own: two uploads of the same content may be writing at once.
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as handle:
            handle.write(data)
        temporary = Path(handle.name)
        try:
            temporary.replace(path)
        except OSError:
            if not path.exists():
                raise
        finally:
            temporary.unlink(missing_ok=True)
    return relative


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
    extracted = extract(filename, data)
    pages, warnings = extracted.pages, extracted.warnings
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
        content_hash=digest, page_count=len(pages), warnings=warnings, extraction=extracted.meta,
        storage_path=store_original(org_id, digest, filename, data))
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
