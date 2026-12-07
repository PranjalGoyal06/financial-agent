from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    poolclass=NullPool,
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


_REPO_ROOT = Path(__file__).resolve().parents[2]
_BASELINE_REVISION = "323651193d53"


def _run_migrations(database_url: str) -> None:
    """Bring the schema to the latest Alembic revision.

    A database created before Alembic was adopted (tables present, no
    ``alembic_version``) is stamped at the baseline first, since the baseline
    migration reproduces exactly that schema.
    """
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", database_url)

    tables = asyncio.run(_existing_tables())
    if "alembic_version" not in tables and "users" in tables:
        command.stamp(cfg, _BASELINE_REVISION)
    command.upgrade(cfg, "head")


async def _existing_tables() -> set[str]:
    async with engine.connect() as connection:
        names = await connection.run_sync(lambda c: inspect(c).get_table_names())
    return set(names)


async def _ensure_default_user() -> None:
    """A fresh database has no rows; the single local user must exist for chat."""
    from sqlalchemy.dialects.postgresql import insert

    from app.models import UserModel

    async with AsyncSessionLocal() as session, session.begin():
        await session.execute(
            insert(UserModel).values(id=settings.default_user_id).on_conflict_do_nothing()
        )


async def init_db() -> None:
    from app.checkpointer import get_checkpointer_context

    await asyncio.to_thread(_run_migrations, settings.database_url)
    await _ensure_default_user()

    async with get_checkpointer_context() as checkpointer:
        await checkpointer.setup()


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
