"""recommendation log

Revision ID: c5e8a1f00005
Revises: b7d1c0de0004
Create Date: 2026-12-06 00:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5e8a1f00005"
down_revision: Union[str, Sequence[str], None] = "b7d1c0de0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "recommendation_log",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(80), nullable=False),
        sa.Column("ticker", sa.String(40), nullable=False),
        sa.Column("recommendation", sa.String(40), nullable=False),
        sa.Column("confidence_score", sa.Integer()),
        sa.Column("target_price", sa.Numeric(18, 4)),
        sa.Column("price_at_recommendation", sa.Numeric(18, 4)),
        sa.Column("currency", sa.String(8)),
        sa.Column("recommended_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recommendation_log_run_id", "recommendation_log", ["run_id"])
    op.create_index("ix_recommendation_log_ticker", "recommendation_log", ["ticker"])
    op.create_index("ix_recommendation_log_recommended_on", "recommendation_log", ["recommended_on"])


def downgrade() -> None:
    op.drop_table("recommendation_log")
