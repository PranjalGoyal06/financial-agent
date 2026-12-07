"""chat session management: pinned, archived, title source

Revision ID: d7a3c2b10006
Revises: c5e8a1f00005
Create Date: 2026-12-07 00:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7a3c2b10006"
down_revision: Union[str, Sequence[str], None] = "c5e8a1f00005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("chat_sessions", sa.Column("title_source", sa.String(16), nullable=False, server_default="default"))
    op.add_column("chat_sessions", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("chat_sessions", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Sessions that already have a real title keep it.
    op.execute("UPDATE chat_sessions SET title_source = 'user' WHERE title <> 'New Chat'")


def downgrade() -> None:
    op.drop_column("chat_sessions", "archived")
    op.drop_column("chat_sessions", "pinned")
    op.drop_column("chat_sessions", "title_source")
