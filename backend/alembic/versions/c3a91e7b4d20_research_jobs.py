"""Add research job status tracking.

Revision ID: c3a91e7b4d20
Revises: 9f2a6c1d4e80
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3a91e7b4d20"
down_revision: Union[str, None] = "9f2a6c1d4e80"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_jobs",
        sa.Column("query", sa.String(length=128), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=True),
        sa.Column("exchange", sa.String(length=8), server_default="NSE", nullable=False),
        sa.Column("stock_id", sa.UUID(), nullable=True),
        sa.Column("report_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="PENDING", nullable=False),
        sa.Column("current_step", sa.String(length=64), nullable=True),
        sa.Column("steps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("coverage", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'COMPLETED', 'PARTIAL', 'FAILED')",
            name="ck_research_jobs_status",
        ),
        sa.ForeignKeyConstraint(["report_id"], ["research_reports.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["stock_id"], ["stocks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_research_jobs_stock_id"), "research_jobs", ["stock_id"], unique=False)
    op.create_index(op.f("ix_research_jobs_symbol"), "research_jobs", ["symbol"], unique=False)
    op.create_index("ix_research_jobs_status_created_at", "research_jobs", ["status", "created_at"], unique=False)
    op.create_index("ix_research_jobs_symbol_created_at", "research_jobs", ["symbol", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_research_jobs_symbol_created_at", table_name="research_jobs")
    op.drop_index("ix_research_jobs_status_created_at", table_name="research_jobs")
    op.drop_index(op.f("ix_research_jobs_symbol"), table_name="research_jobs")
    op.drop_index(op.f("ix_research_jobs_stock_id"), table_name="research_jobs")
    op.drop_table("research_jobs")
