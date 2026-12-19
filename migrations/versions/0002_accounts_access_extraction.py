"""account security, per-user document access, extraction metadata

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True)))
    op.add_column("documents", sa.Column("restricted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("document_versions", sa.Column(
        "extraction", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.add_column("document_versions", sa.Column(
        "storage_path", sa.String(300), nullable=False, server_default=""))
    op.create_table(
        "document_access",
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"),
                  nullable=False),
    )
    op.create_index("ix_document_access_org_id", "document_access", ["org_id"])


def downgrade() -> None:
    op.drop_table("document_access")
    for table, column in (("document_versions", "storage_path"), ("document_versions", "extraction"),
                          ("documents", "restricted"), ("users", "locked_until"),
                          ("users", "failed_logins"), ("users", "token_version")):
        op.drop_column(table, column)
