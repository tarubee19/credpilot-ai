"""HTTP API. Every query is scoped to the authenticated user's organisation."""
import logging
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Literal, cast

import jwt
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import CursorResult, select, text
from sqlalchemy.orm import Session

from .. import __version__, accounts
from .. import db as database
from ..agents import service
from ..config import ROOT, get_settings
from ..db import LINE_ITEMS
from ..documents.access import hidden_document_ids, result_is_visible
from ..documents.ingest import DOC_TYPES, POLICY_TYPES, IngestError, ingest
from ..finance import calc
from ..llm import provider as llm
from ..logs import configure_logging
from ..models import (
    AgentTask,
    AuditEvent,
    Chunk,
    Company,
    CreditAssessment,
    Document,
    DocumentAccess,
    DocumentVersion,
    FinancialStatement,
    Loan,
    PolicyRule,
    User,
    Workflow,
)
from ..policy import temporal
from ..security import ROLES, audit, issue_token, read_token, verify_password

log = logging.getLogger("credpilot")


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(get_settings().log_format)
    get_settings().validate_runtime()
    yield


_production = get_settings().env == "production"
app = FastAPI(title="CredPilot AI", version=__version__, lifespan=lifespan,
              description="Evidence-backed credit decision support. Does not approve loans.",
              docs_url=None if _production else "/docs", redoc_url=None,
              openapi_url=None if _production else "/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","),
                   allow_methods=["GET", "POST", "PATCH", "PUT"],
                   allow_headers=["Authorization", "Content-Type"])

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def limit_and_log(request: Request, call_next):
    """Per-client sliding-window rate limit (single process) and access logging."""
    now = time.monotonic()
    login = request.url.path == "/api/auth/login"
    key = f"{request.client.host if request.client else '?'}:{'login' if login else 'api'}"
    limit = get_settings().login_rate_limit_per_minute if login else get_settings().rate_limit_per_minute
    bucket = _hits[key]
    while bucket and bucket[0] < now - 60:
        bucket.popleft()
    if len(bucket) >= limit:
        return JSONResponse({"detail": "rate limit exceeded"}, status_code=429, headers={"Retry-After": "60"})
    bucket.append(now)
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > (get_settings().max_upload_mb + 1) * 1024 * 1024:
        return JSONResponse({"detail": "request body too large"}, status_code=413)
    request_id = uuid.uuid4().hex[:16]
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - last line of defence: no internals in the response
        log.exception("unhandled error", extra={"request_id": request_id, "error": type(exc).__name__})
        response = JSONResponse({"detail": "internal error", "request_id": request_id}, status_code=500)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code,
             (time.monotonic() - now) * 1000, extra={"request_id": request_id})
    return response


@app.exception_handler(IngestError)
async def ingest_error(_: Request, exc: IngestError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(accounts.AccountError)
async def account_error(_: Request, exc: accounts.AccountError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(llm.LLMConfigError)
async def llm_config_error(_: Request, exc: llm.LLMConfigError):
    return JSONResponse({"detail": f"Language model unavailable: {exc}. No rule-based answer was substituted."},
                        status_code=503)


def get_db():
    with database.session() as db:
        yield db


DB = Annotated[Session, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)


def current_user(db: DB, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:
    if cred is None:
        raise HTTPException(401, "authentication required")
    try:
        user_id, version = read_token(cred.credentials)
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "invalid or expired token") from None
    user = db.get(User, user_id)
    if user is None or not user.active:
        raise HTTPException(401, "invalid user")
    if version != user.token_version:
        raise HTTPException(401, "session ended; sign in again")
    return user


def require(role: str):
    def check(user: Annotated[User, Depends(current_user)]) -> User:
        if ROLES[user.role] < ROLES[role]:
            raise HTTPException(403, f"requires the {role} role")
        return user
    return check


Viewer = Annotated[User, Depends(require("viewer"))]
Analyst = Annotated[User, Depends(require("analyst"))]
Admin = Annotated[User, Depends(require("admin"))]


def owned(db: Session, model, ident, user: User):
    """Fetch by id within the caller's organisation; other tenants' rows look absent."""
    row = db.get(model, ident)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(404, "not found")
    return row


def _plain(row, fields: list[str]) -> dict:
    out = {}
    for f in fields:
        v = getattr(row, f)
        out[f] = v.isoformat() if isinstance(v, date) else str(v) if f in LINE_ITEMS and v is not None else v
    return out


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class Query(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    company_id: int | None = None
    as_of: date | None = None
    human_review: bool = False


class Review(BaseModel):
    action: Literal["accept", "reject", "escalate"]
    note: str = Field(default="", max_length=2000)


class Approval(BaseModel):
    status: Literal["approved", "rejected", "draft"]
    effective_from: date | None = None
    effective_to: date | None = None
    supersedes_id: int | None = None


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/health/ready")
def ready(db: DB):
    try:
        db.execute(text("select 1 from alembic_version"))
    except Exception:  # noqa: BLE001
        raise HTTPException(503, "database not ready") from None
    s = get_settings()
    return {"status": "ready", "llm_provider": s.llm_provider, "llm_model": s.llm_model,
            "embedding_provider": s.embedding_provider, "reranker": s.reranker}


@app.post("/api/auth/login")
def login(body: Login, db: DB):
    user, attempted = accounts.authenticate(db, body.email, body.password)
    if user is None:
        if attempted is not None:
            audit(db, attempted.org_id, attempted.id, "auth.login_failed")
        db.commit()
        raise HTTPException(401, "incorrect email or password")
    audit(db, user.org_id, user.id, "auth.login")
    db.commit()
    return {"access_token": issue_token(user.id, user.token_version), "role": user.role, "email": user.email}


@app.get("/api/me")
def me(user: Viewer):
    return {"email": user.email, "role": user.role, "org_id": user.org_id}


@app.post("/api/auth/logout")
def logout(user: Viewer, db: DB):
    """Ends every session of this account, on all devices."""
    user.token_version += 1
    audit(db, user.org_id, user.id, "auth.logout")
    db.commit()
    return {"status": "signed out"}


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@app.post("/api/auth/password")
def change_password(body: PasswordChange, user: Viewer, db: DB):
    if not verify_password(body.current_password, user.password_hash):
        audit(db, user.org_id, user.id, "auth.password_change_failed")
        db.commit()
        raise HTTPException(403, "current password is incorrect")
    accounts.set_password(user, body.new_password)
    audit(db, user.org_id, user.id, "auth.password_changed")
    db.commit()
    return {"access_token": issue_token(user.id, user.token_version)}


# --- user administration (own organisation only) ---------------------------------------
class NewUser(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)
    role: Literal["admin", "analyst", "viewer"]


class UserChange(BaseModel):
    role: Literal["admin", "analyst", "viewer"] | None = None
    active: bool | None = None
    password: str | None = Field(default=None, max_length=200)


def _user(u: User) -> dict:
    return {"id": u.id, "email": u.email, "role": u.role, "active": u.active,
            "locked": bool(u.locked_until and u.locked_until > datetime.now(UTC))}


@app.get("/api/users")
def users(user: Admin, db: DB):
    return [_user(u) for u in db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.email))]


@app.post("/api/users", status_code=201)
def create_user(body: NewUser, user: Admin, db: DB):
    created = accounts.create_user(db, user.org_id, body.email, body.password, body.role)
    audit(db, user.org_id, user.id, "user.create", target_user_id=created.id, role=created.role)
    db.commit()
    return _user(created)


@app.patch("/api/users/{user_id}")
def change_user(user_id: int, body: UserChange, user: Admin, db: DB):
    target = owned(db, User, user_id, user)
    if target.id == user.id and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(422, "administrators cannot disable or demote their own account")
    if body.password is not None:
        accounts.set_password(target, body.password)
    if body.role is not None and body.role != target.role:
        target.role = body.role
        target.token_version += 1
    if body.active is not None and body.active != target.active:
        target.active = body.active
        target.token_version += 1
    audit(db, user.org_id, user.id, "user.update", target_user_id=target.id, role=target.role,
          active=target.active, password_reset=body.password is not None)
    db.commit()
    return _user(target)


@app.get("/api/llm/status")
def llm_status(user: Viewer):
    """Configured mode and whether the provider accepts the key and model (cached)."""
    return llm.status()


@app.get("/api/companies")
def companies(user: Viewer, db: DB):
    rows = db.scalars(select(Company).where(Company.org_id == user.org_id).order_by(Company.name))
    return [_plain(c, ["id", "name", "industry", "ticker", "is_synthetic", "description"]) for c in rows]


@app.get("/api/companies/{company_id}/financials")
def financials(company_id: int, user: Viewer, db: DB):
    company = owned(db, Company, company_id, user)
    rows = db.scalars(select(FinancialStatement).where(FinancialStatement.company_id == company.id)
                      .order_by(FinancialStatement.fiscal_year, FinancialStatement.statement_version)).all()
    fields = ["id", "fiscal_year", "statement_version", "is_current", "is_restatement", "currency", "unit",
              "source_type", "source_ref", "period_end", "filed_date", *LINE_ITEMS]
    statements = [_plain(r, fields) for r in rows]
    current = [s for s in statements if s["is_current"]]
    return {"company": _plain(company, ["id", "name", "industry", "is_synthetic", "description"]),
            "statements": statements,
            "ratios": {s["fiscal_year"]: [r.to_dict() for r in calc.calculate_all(current, s["fiscal_year"])]
                       for s in current},
            "loans": [_plain(x, ["id", "loan_type", "status", "start_date", "maturity_date"])
                      | {"principal": float(x.principal), "outstanding": float(x.outstanding),
                         "interest_rate": float(x.interest_rate)}
                      for x in db.scalars(select(Loan).where(Loan.company_id == company.id))],
            "assessments": [_plain(a, ["id", "assessment_date", "rating", "outcome", "note"])
                            for a in db.scalars(select(CreditAssessment)
                                                .where(CreditAssessment.company_id == company.id))]}


def _version(v: DocumentVersion) -> dict:
    return {"id": v.id, "version": v.version_label, "status": v.approval_status, "filename": v.filename,
            "effective_from": v.effective_from and v.effective_from.isoformat(),
            "effective_to": v.effective_to and v.effective_to.isoformat(),
            "publication_date": v.publication_date and v.publication_date.isoformat(),
            "approval_date": v.approval_date and v.approval_date.isoformat(),
            "upload_date": v.upload_date.isoformat(), "supersedes_id": v.supersedes_id, "source": v.source,
            "content_hash": v.content_hash, "page_count": v.page_count, "warnings": v.warnings,
            "pages": (v.extraction or {}).get("pages", [])}


def readable_version(db: Session, version_id: int, user: User) -> DocumentVersion:
    version = owned(db, DocumentVersion, version_id, user)
    if version.document_id in hidden_document_ids(db, user):
        raise HTTPException(404, "not found")
    return version


@app.get("/api/documents")
def documents(user: Viewer, db: DB):
    hidden = hidden_document_ids(db, user)
    rows = [d for d in db.scalars(select(Document).where(Document.org_id == user.org_id)
                                  .order_by(Document.title)) if d.id not in hidden]
    return [{"id": d.id, "doc_key": d.doc_key, "title": d.title, "doc_type": d.doc_type,
             "company_id": d.company_id, "restricted": d.restricted,
             "versions": [_version(v) for v in sorted(d.versions, key=lambda v: v.id)]} for d in rows]


@app.post("/api/documents", status_code=201)
def upload(user: Analyst, db: DB, file: Annotated[UploadFile, File()],
           title: Annotated[str, Form(min_length=3, max_length=300)],
           doc_type: Annotated[str | None, Form()] = None,
           doc_key: Annotated[str | None, Form(max_length=160)] = None,
           version_label: Annotated[str, Form(max_length=30)] = "1.0",
           company_id: Annotated[int | None, Form()] = None,
           effective_from: Annotated[date | None, Form()] = None,
           effective_to: Annotated[date | None, Form()] = None,
           publication_date: Annotated[date | None, Form()] = None):
    """Uploads are always drafts. Only an administrator can approve them."""
    if doc_type and doc_type not in DOC_TYPES:
        raise HTTPException(422, "unknown document type")
    if company_id is not None:
        owned(db, Company, company_id, user)
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "file too large")
    name = (file.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:300]
    hidden = hidden_document_ids(db, user)
    if hidden and doc_key and db.scalar(select(Document.id).where(
            Document.org_id == user.org_id, Document.doc_key == doc_key, Document.id.in_(hidden))):
        raise HTTPException(403, "you cannot add a version to that document")
    version, created = ingest(
        db, org_id=user.org_id, filename=name, data=data, title=title, doc_type=doc_type, doc_key=doc_key,
        version_label=version_label, company_id=company_id, effective_from=effective_from,
        effective_to=effective_to, publication_date=publication_date, source=f"upload by user {user.id}")
    if version.document_id in hidden:  # identical content belongs to a document they cannot read
        db.rollback()
        raise HTTPException(409, "this content already exists in the organisation")
    audit(db, user.org_id, user.id, "document.upload", version_id=version.id, duplicate=not created)
    db.commit()
    return {"created": created, "document_id": version.document_id, **_version(version)}


@app.patch("/api/document-versions/{version_id}")
def approve(version_id: int, body: Approval, user: Admin, db: DB):
    version = owned(db, DocumentVersion, version_id, user)
    if body.supersedes_id is not None:
        prior = owned(db, DocumentVersion, body.supersedes_id, user)
        if prior.document_id != version.document_id or prior.id == version.id:
            raise HTTPException(422, "a version can only supersede another version of the same document")
        version.supersedes_id = prior.id
    version.effective_from = body.effective_from or version.effective_from
    version.effective_to = body.effective_to or version.effective_to
    if version.effective_from and version.effective_to and version.effective_to < version.effective_from:
        raise HTTPException(422, "effective_to precedes effective_from")
    if body.status == "approved" and version.effective_from is None:
        raise HTTPException(422, "an effective_from date is required to approve a version")
    version.approval_status = body.status
    version.approval_date = date.today() if body.status == "approved" else None
    audit(db, user.org_id, user.id, f"document.{body.status}", version_id=version.id)
    db.commit()
    return _version(version)


@app.get("/api/document-versions/{version_id}/chunks")
def chunks(version_id: int, user: Viewer, db: DB):
    version = readable_version(db, version_id, user)
    rows = db.scalars(select(Chunk).where(Chunk.version_id == version.id).order_by(Chunk.chunk_index))
    rules = db.scalars(select(PolicyRule).where(PolicyRule.version_id == version.id))
    return {"version": _version(version), "figures": (version.extraction or {}).get("figures", []),
            "chunks": [_plain(c, ["id", "page", "section", "text", "suspicious"]) for c in rows],
            "rules": [{"metric": r.metric, "operator": r.operator, "threshold": float(r.threshold),
                       "severity": r.severity, "quote": r.quote} for r in rules]}


@app.get("/api/document-versions/{version_id}/file")
def original(version_id: int, user: Viewer, db: DB):
    version = readable_version(db, version_id, user)
    path = get_settings().var_dir / version.storage_path
    if not version.storage_path or not path.is_file():
        raise HTTPException(404, "the original file is not stored")
    audit(db, user.org_id, user.id, "document.download", version_id=version.id)
    db.commit()
    return FileResponse(path, filename=version.filename, media_type="application/octet-stream")


class AccessRule(BaseModel):
    restricted: bool
    user_ids: list[int] = Field(default_factory=list, max_length=500)


@app.put("/api/documents/{document_id}/access")
def document_access(document_id: int, body: AccessRule, user: Admin, db: DB):
    document = owned(db, Document, document_id, user)
    if body.restricted and document.doc_type in POLICY_TYPES:
        raise HTTPException(422, "policy documents apply to everyone and cannot be restricted")
    for ident in body.user_ids:
        owned(db, User, ident, user)
    document.restricted = body.restricted
    db.query(DocumentAccess).filter(DocumentAccess.document_id == document.id).delete()
    if body.restricted:
        db.add_all(DocumentAccess(document_id=document.id, user_id=i, org_id=user.org_id)
                   for i in sorted(set(body.user_ids)))
    audit(db, user.org_id, user.id, "document.access", document_id=document.id,
          restricted=body.restricted, user_ids=sorted(set(body.user_ids)))
    db.commit()
    return {"document_id": document.id, "restricted": document.restricted,
            "user_ids": sorted(set(body.user_ids)) if body.restricted else []}


@app.get("/api/chunks/{chunk_id}")
def chunk(chunk_id: int, user: Viewer, db: DB):
    row = owned(db, Chunk, chunk_id, user)
    version = readable_version(db, row.version_id, user)
    return {**_plain(row, ["id", "page", "section", "text", "suspicious"]),
            "title": version.document.title, "version": _version(version)}


@app.get("/api/policy")
def policy(user: Viewer, db: DB, as_of: date | None = None):
    return temporal.resolve(db, user.org_id, as_of or date.today())


@app.post("/api/query")
def query(body: Query, user: Viewer):
    return service.run(user.org_id, user.id, body.question, company_id=body.company_id, as_of=body.as_of,
                       human_review=body.human_review)


@app.get("/api/workflows")
def workflows(user: Viewer, db: DB, limit: int = 30):
    rows = db.scalars(select(Workflow).where(Workflow.org_id == user.org_id)
                      .order_by(Workflow.created_at.desc()).limit(min(max(limit, 1), 100)))
    return [{"workflow_id": w.id, "question": w.question, "status": w.status, "latency_ms": w.latency_ms,
             "created_at": w.created_at.isoformat()} for w in rows]


@app.get("/api/workflows/{workflow_id}")
def workflow(workflow_id: str, user: Viewer, db: DB):
    w = owned(db, Workflow, workflow_id, user)
    if not result_is_visible(db, user, w.result or {}):
        raise HTTPException(404, "not found")
    tasks = db.scalars(select(AgentTask).where(AgentTask.workflow_id == w.id).order_by(AgentTask.seq))
    return {"workflow_id": w.id, "question": w.question, "status": w.status, "latency_ms": w.latency_ms,
            "input_tokens": w.input_tokens, "output_tokens": w.output_tokens, **(w.result or {}),
            "tasks": [_plain(t, ["node", "status", "duration_ms", "detail"]) for t in tasks]}


@app.post("/api/workflows/{workflow_id}/review")
def review(workflow_id: str, body: Review, user: Analyst, db: DB):
    w = owned(db, Workflow, workflow_id, user)
    if not result_is_visible(db, user, w.result or {}):
        raise HTTPException(404, "not found")
    # Claim the pending review atomically so it cannot be resumed twice.
    claimed = cast(CursorResult, db.execute(
        text("update workflows set status='reviewing' where id=:i and status='awaiting_review'"), {"i": w.id}))
    db.commit()
    if claimed.rowcount != 1:
        raise HTTPException(409, "this workflow is not awaiting review")
    db.refresh(w)
    try:
        return service.resume(w, user.id, body.action, body.note)
    except Exception:
        db.execute(text("update workflows set status='awaiting_review' where id=:i"), {"i": w.id})
        db.commit()
        raise


@app.get("/api/audit")
def audit_log(user: Admin, db: DB, limit: int = 100):
    rows = db.scalars(select(AuditEvent).where(AuditEvent.org_id == user.org_id)
                      .order_by(AuditEvent.id.desc()).limit(min(max(limit, 1), 500)))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "detail": a.detail,
             "created_at": a.created_at.isoformat()} for a in rows]


@app.get("/api/evaluation")
def evaluation(user: Viewer):
    import json

    path = ROOT / "evaluation" / "results" / "latest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"available": False}
