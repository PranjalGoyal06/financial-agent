"""Canonical instrument identity.

Every ticker column now holds the exchange symbol (RELIANCE.NS / RELIANCE.BO)
and references instruments.ticker:

- holdings and watchlist_items are normalised (renames applied, suffix added
  from the exchange), de-duplicated, and get foreign keys to instruments;
- artifacts get a ``ticker`` column, backfilled from their "target:" tag;
- artifacts.metadata_json values that were double-encoded JSON strings are
  unwrapped into real JSON objects.

Revision ID: b7d1c0de0004
Revises: 4e3c9e9e0c20
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d1c0de0004"
down_revision: str | None = "4e3c9e9e0c20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# SQL mirror of app.instruments.identity.to_symbol for existing rows.
_RENAMES = {"TATAMOTORS": "TMPV", "GOLD1": "GOLDBEES"}


def _to_symbol_sql(col: str, exchange_sql: str) -> str:
    base = f"regexp_replace(upper(trim({col})), '\\.(NS|BO)$', '')"
    suffix = (
        f"CASE WHEN upper(trim({col})) LIKE '%.BO' THEN '.BO' "
        f"WHEN upper(trim({col})) LIKE '%.NS' THEN '.NS' "
        f"WHEN upper(coalesce({exchange_sql}, '')) = 'BSE' THEN '.BO' ELSE '.NS' END"
    )
    renamed = "CASE " + " ".join(f"WHEN {base} = '{old}' THEN '{new}'" for old, new in _RENAMES.items()) + f" ELSE {base} END"
    return f"CASE WHEN trim({col}) LIKE '^%' THEN upper(trim({col})) ELSE ({renamed}) || ({suffix}) END"


_DELETE_BARE_DUPLICATES = """
    DELETE FROM instruments i
    WHERE i.ticker !~ '[.^]'
      AND EXISTS (SELECT 1 FROM instruments j WHERE j.ticker = i.ticker || '.NS')
      AND NOT EXISTS (SELECT 1 FROM holdings h WHERE h.canonical_ticker = i.ticker)
      AND NOT EXISTS (SELECT 1 FROM watchlist_items w WHERE w.canonical_ticker = i.ticker)
      AND NOT EXISTS (SELECT 1 FROM artifacts a WHERE a.ticker = i.ticker)
"""


def upgrade() -> None:
    op.execute(f"UPDATE holdings SET canonical_ticker = {_to_symbol_sql('canonical_ticker', 'exchange')}")
    op.execute(f"UPDATE watchlist_items SET canonical_ticker = {_to_symbol_sql('canonical_ticker', 'exchange')}")

    # Normalisation can make two items in one watchlist identical; keep the oldest.
    op.execute(
        """
        DELETE FROM watchlist_items w USING watchlist_items d
        WHERE w.watchlist_id = d.watchlist_id AND w.canonical_ticker = d.canonical_ticker
          AND (w.added_at, w.id) > (d.added_at, d.id)
        """
    )

    # artifacts.ticker from the "target:" tag of ticker artifacts.
    op.add_column("artifacts", sa.Column("ticker", sa.String(length=40), nullable=True))
    target = "substring(tags from '\"target:([^\"]+)\"')"
    op.execute(
        f"UPDATE artifacts SET ticker = {_to_symbol_sql(target, 'NULL')} "
        "WHERE tags LIKE '%\"type:ticker\"%' AND tags LIKE '%\"target:%'"
    )

    # Every referenced symbol must exist in instruments before the foreign keys go on.
    op.execute(
        """
        INSERT INTO instruments (ticker, canonical_ticker, display_name, exchange, aliases, last_synced_at)
        SELECT s, regexp_replace(s, '\\.(NS|BO)$', ''), regexp_replace(s, '\\.(NS|BO)$', ''),
               CASE WHEN s LIKE '%.BO' THEN 'BSE' ELSE 'NSE' END, '[]', now()
        FROM (
            SELECT canonical_ticker AS s FROM holdings
            UNION SELECT canonical_ticker FROM watchlist_items
            UNION SELECT ticker FROM artifacts WHERE ticker IS NOT NULL
        ) refs
        WHERE s NOT IN (SELECT ticker FROM instruments)
        """
    )

    # Legacy rows keyed by a bare base ticker duplicate their ".NS" sibling.
    op.execute(_DELETE_BARE_DUPLICATES)

    op.create_foreign_key(
        "holdings_canonical_ticker_fkey", "holdings", "instruments",
        ["canonical_ticker"], ["ticker"], onupdate="CASCADE",
    )
    op.create_foreign_key(
        "watchlist_items_canonical_ticker_fkey", "watchlist_items", "instruments",
        ["canonical_ticker"], ["ticker"], onupdate="CASCADE",
    )
    op.create_foreign_key(
        "artifacts_ticker_fkey", "artifacts", "instruments",
        ["ticker"], ["ticker"], onupdate="CASCADE", ondelete="SET NULL",
    )
    op.create_index("ix_artifacts_ticker", "artifacts", ["ticker"])
    op.create_unique_constraint(
        "uq_watchlist_items_watchlist_ticker", "watchlist_items", ["watchlist_id", "canonical_ticker"]
    )

    # Unwrap double-encoded JSON: '"{\"a\": 1}"' -> '{"a": 1}'.
    op.execute(
        "UPDATE artifacts SET metadata_json = (metadata_json #>> '{}')::jsonb "
        "WHERE jsonb_typeof(metadata_json) = 'string'"
    )


def downgrade() -> None:
    op.drop_constraint("uq_watchlist_items_watchlist_ticker", "watchlist_items", type_="unique")
    op.drop_index("ix_artifacts_ticker", table_name="artifacts")
    op.drop_constraint("artifacts_ticker_fkey", "artifacts", type_="foreignkey")
    op.drop_constraint("watchlist_items_canonical_ticker_fkey", "watchlist_items", type_="foreignkey")
    op.drop_constraint("holdings_canonical_ticker_fkey", "holdings", type_="foreignkey")
    op.drop_column("artifacts", "ticker")
