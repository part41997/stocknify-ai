"""Add fundamental research fields, source URLs, and publication dates.

Revision ID: 9f2a6c1d4e80
Revises: 7c4e1a9b2d10
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9f2a6c1d4e80"
down_revision: Union[str, None] = "7c4e1a9b2d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("financial_results", sa.Column("net_profit_margin", sa.Numeric(10, 4), nullable=True))
    op.add_column("financial_results", sa.Column("total_assets", sa.Numeric(20, 2), nullable=True))
    op.add_column("financial_results", sa.Column("total_liabilities", sa.Numeric(20, 2), nullable=True))
    op.add_column("financial_results", sa.Column("total_debt", sa.Numeric(20, 2), nullable=True))
    op.add_column("financial_results", sa.Column("cash_flow", sa.Numeric(20, 2), nullable=True))
    op.add_column("financial_results", sa.Column("roe", sa.Numeric(10, 4), nullable=True))
    op.add_column("financial_results", sa.Column("roce", sa.Numeric(10, 4), nullable=True))
    op.add_column("financial_results", sa.Column("source_url", sa.String(length=1024), nullable=True))
    op.add_column("financial_results", sa.Column("publication_date", sa.Date(), nullable=True))

    op.add_column("shareholding_patterns", sa.Column("source", sa.String(length=64), nullable=True))
    op.add_column("shareholding_patterns", sa.Column("source_url", sa.String(length=1024), nullable=True))
    op.add_column("shareholding_patterns", sa.Column("publication_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("shareholding_patterns", "publication_date")
    op.drop_column("shareholding_patterns", "source_url")
    op.drop_column("shareholding_patterns", "source")

    op.drop_column("financial_results", "publication_date")
    op.drop_column("financial_results", "source_url")
    op.drop_column("financial_results", "roce")
    op.drop_column("financial_results", "roe")
    op.drop_column("financial_results", "cash_flow")
    op.drop_column("financial_results", "total_debt")
    op.drop_column("financial_results", "total_liabilities")
    op.drop_column("financial_results", "total_assets")
    op.drop_column("financial_results", "net_profit_margin")
