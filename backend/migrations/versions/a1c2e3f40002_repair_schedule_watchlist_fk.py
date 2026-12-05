"""Repair research_schedules.watchlist_id on pre-Alembic databases.

Databases created before Alembic got this column from an ad-hoc
``ALTER TABLE ... ADD COLUMN`` with no index or foreign key. Fresh databases
already have both from the baseline, so every statement here is idempotent.

Revision ID: a1c2e3f40002
Revises: 323651193d53
"""
from collections.abc import Sequence

from alembic import op

revision: str = "a1c2e3f40002"
down_revision: str | None = "323651193d53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_research_schedules_watchlist_id "
        "ON research_schedules (watchlist_id)"
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_constraint c
            JOIN pg_class t ON t.oid = c.conrelid
            WHERE t.relname = 'research_schedules' AND c.contype = 'f'
              AND c.confrelid = 'watchlists'::regclass
          ) THEN
            UPDATE research_schedules SET watchlist_id = NULL
             WHERE watchlist_id IS NOT NULL
               AND watchlist_id NOT IN (SELECT id FROM watchlists);
            ALTER TABLE research_schedules
              ADD CONSTRAINT research_schedules_watchlist_id_fkey
              FOREIGN KEY (watchlist_id) REFERENCES watchlists (id) ON DELETE SET NULL;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    pass  # Repair-only migration: nothing to undo.
