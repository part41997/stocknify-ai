"""Add provider, retrieval, and quality fields for market data.

Revision ID: 7c4e1a9b2d10
Revises: 2bc13bb08342
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7c4e1a9b2d10"
down_revision: Union[str, None] = "2bc13bb08342"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stocks",
        sa.Column("instrument_type", sa.String(length=16), server_default="equity", nullable=False),
    )
    op.add_column("stocks", sa.Column("provider_symbol", sa.String(length=32), nullable=True))
    op.create_index("ix_stocks_provider_symbol", "stocks", ["provider_symbol"])
    op.create_check_constraint(
        "ck_stocks_instrument_type",
        "stocks",
        "instrument_type IN ('equity', 'index')",
    )

    for table_name in ("stock_prices", "intraday_prices"):
        op.add_column(
            table_name,
            sa.Column("provider", sa.String(length=32), server_default="unknown", nullable=False),
        )
        op.add_column(table_name, sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=True))
        op.add_column(
            table_name,
            sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        )
        op.add_column(
            table_name,
            sa.Column("quality_status", sa.String(length=16), server_default="complete", nullable=False),
        )
        op.execute(sa.text(f"UPDATE {table_name} SET source_timestamp = timestamp WHERE source_timestamp IS NULL"))
        op.alter_column(table_name, "source_timestamp", nullable=False)
        op.create_check_constraint(
            f"ck_{table_name}_quality_status",
            table_name,
            "quality_status IN ('complete', 'incomplete', 'stale', 'partial')",
        )


def downgrade() -> None:
    for table_name in ("intraday_prices", "stock_prices"):
        op.drop_constraint(f"ck_{table_name}_quality_status", table_name, type_="check")
        op.drop_column(table_name, "quality_status")
        op.drop_column(table_name, "retrieved_at")
        op.drop_column(table_name, "source_timestamp")
        op.drop_column(table_name, "provider")

    op.drop_constraint("ck_stocks_instrument_type", "stocks", type_="check")
    op.drop_index("ix_stocks_provider_symbol", table_name="stocks")
    op.drop_column("stocks", "provider_symbol")
    op.drop_column("stocks", "instrument_type")
