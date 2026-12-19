"""Relational model. Every tenant-owned row carries org_id."""
from datetime import UTC, date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .db import LINE_ITEMS

EMBEDDING_DIM = 384


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


def org_fk():
    return mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)


class Organisation(Base):
    __tablename__ = "organisations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)


class RoleOrg(Base):
    __tablename__ = "role_orgs"
    role_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    org_id: Mapped[int] = org_fk()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    email: Mapped[str] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20))  # admin | analyst | viewer
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(default=0)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    name: Mapped[str] = mapped_column(String(200))
    industry: Mapped[str] = mapped_column(String(80), default="Unclassified")
    ticker: Mapped[str | None] = mapped_column(String(20))
    cik: Mapped[str | None] = mapped_column(String(20))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str] = mapped_column(Text, default="")


class FinancialStatement(Base):
    """One company-year. Restatements add a new version; only one is current."""
    __tablename__ = "financial_statements"
    __table_args__ = (UniqueConstraint("company_id", "fiscal_year", "statement_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    fiscal_year: Mapped[int]
    period_end: Mapped[date] = mapped_column(Date)
    filed_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    unit: Mapped[str] = mapped_column(String(12), default="millions")
    statement_version: Mapped[int] = mapped_column(default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    is_restatement: Mapped[bool] = mapped_column(Boolean, default=False)
    source_type: Mapped[str] = mapped_column(String(20), default="synthetic")
    source_ref: Mapped[str] = mapped_column(String(300), default="")


for _name in LINE_ITEMS:
    setattr(FinancialStatement, _name, mapped_column(_name, Numeric(20, 3), nullable=True))


class SecFact(Base):
    __tablename__ = "sec_facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    tag: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(20))
    value: Mapped[Decimal] = mapped_column(Numeric(24, 3))
    fiscal_year: Mapped[int]
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    filed: Mapped[date] = mapped_column(Date)
    form: Mapped[str] = mapped_column(String(20))
    accession: Mapped[str] = mapped_column(String(40))


class Loan(Base):
    __tablename__ = "loans"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    loan_type: Mapped[str] = mapped_column(String(40))
    principal: Mapped[Decimal] = mapped_column(Numeric(20, 3))
    outstanding: Mapped[Decimal] = mapped_column(Numeric(20, 3))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    unit: Mapped[str] = mapped_column(String(12), default="millions")
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3))
    start_date: Mapped[date] = mapped_column(Date)
    maturity_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))


class CreditAssessment(Base):
    __tablename__ = "credit_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    assessment_date: Mapped[date] = mapped_column(Date)
    rating: Mapped[str] = mapped_column(String(10))
    outcome: Mapped[str] = mapped_column(String(30))  # historical record, synthetic
    note: Mapped[str] = mapped_column(Text, default="")


class Document(Base):
    """A logical document family, e.g. 'commercial-lending-policy'."""
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("org_id", "doc_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    doc_key: Mapped[str] = mapped_column(String(160))
    doc_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", cascade="all, delete-orphan")


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_label"),
                      UniqueConstraint("org_id", "content_hash"))
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    version_label: Mapped[str] = mapped_column(String(30))
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    approval_date: Mapped[date | None] = mapped_column(Date)
    upload_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    approval_status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved|rejected
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("document_versions.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(300), default="upload")
    filename: Mapped[str] = mapped_column(String(300))
    content_hash: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(default=0)
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    extraction: Mapped[dict] = mapped_column(JSONB, default=dict)  # per-page method, confidence, figures
    storage_path: Mapped[str] = mapped_column(String(300), default="")  # relative to var_dir
    document: Mapped[Document] = relationship(back_populates="versions")


class DocumentAccess(Base):
    """Users allowed to read a restricted document."""
    __tablename__ = "document_access"
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[int] = org_fk()


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int]
    page: Mapped[int]
    section: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text)
    suspicious: Mapped[bool] = mapped_column(Boolean, default=False)  # possible prompt injection
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))


class PolicyRule(Base):
    __tablename__ = "policy_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"))
    metric: Mapped[str] = mapped_column(String(60))
    operator: Mapped[str] = mapped_column(String(2))
    threshold: Mapped[Decimal] = mapped_column(Numeric(20, 4))
    severity: Mapped[str] = mapped_column(String(10))  # hard | advisory
    industry: Mapped[str | None] = mapped_column(String(80))
    quote: Mapped[str] = mapped_column(Text)


class Workflow(Base):
    __tablename__ = "workflows"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[int] = org_fk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30))
    result: Mapped[dict | None] = mapped_column(JSONB)
    latency_ms: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AgentTask(Base):
    __tablename__ = "agent_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int]
    node: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    duration_ms: Mapped[int]
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = org_fk()
    user_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


Index("ix_chunks_embedding", Chunk.embedding, postgresql_using="hnsw",
      postgresql_ops={"embedding": "vector_cosine_ops"})
