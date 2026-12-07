"""Test configuration.

Tests run against a dedicated database (``scale_finance_test`` by default, or
``TEST_DATABASE_URL``) so they never touch the development data. The database is
created on first use. This block must run before any ``app`` import, because the
engine is built from settings at import time.
"""
import os

_DEFAULT_TEST_DB = "postgresql+asyncpg://scale:scale_dev_password@localhost:5432/scale_finance_test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", _DEFAULT_TEST_DB)


def _ensure_test_database(url: str) -> None:
    import asyncio

    import asyncpg
    from sqlalchemy.engine import make_url

    parsed = make_url(url)

    async def _create() -> None:
        try:
            conn = await asyncpg.connect(
                user=parsed.username, password=parsed.password,
                host=parsed.host, port=parsed.port or 5432, database="postgres",
            )
        except Exception:
            return  # No server reachable: DB-backed tests will fail loudly on their own.
        try:
            exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", parsed.database)
            if not exists:
                await conn.execute(f'CREATE DATABASE "{parsed.database}"')
        finally:
            await conn.close()

    asyncio.run(_create())


_ensure_test_database(os.environ["DATABASE_URL"])

import asyncio
from collections.abc import Generator
from uuid import uuid4

import pytest
from app.config import settings
from app.db import AsyncSessionLocal, init_db
from app.main import app
from app.market_data.service import set_market_data
from app.models import MarketSnapshotModel, UserModel
from fastapi.testclient import TestClient
from sqlalchemy import delete


async def _setup_database(user_id: str) -> None:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            user = UserModel(id=user_id)
            session.add(user)

async def _clean_database(user_id: str) -> None:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(delete(UserModel).where(UserModel.id == user_id))
            await session.execute(delete(MarketSnapshotModel))

@pytest.fixture(autouse=True)
def _no_live_title_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chat turns title new sessions with an LLM; tests get the offline fallback unless they stub it."""

    def _offline(*args, **kwargs):
        raise ValueError("LLM calls are disabled in tests.")

    monkeypatch.setattr("app.chat.titles.model_for_role", _offline)


@pytest.fixture(autouse=True)
def _fresh_market_data() -> Generator[None, None, None]:
    """Each test gets an empty in-process market data cache."""
    set_market_data(None)
    yield
    set_market_data(None)


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient with database initialization and user isolation."""
    # Ensure tables exist
    asyncio.run(init_db())
    
    # Generate unique test user ID and inject it
    user_id = f"test-user-{uuid4()}"
    monkeypatch.setattr(settings, "default_user_id", user_id)

    # Clean any remnants and set up user
    asyncio.run(_clean_database(user_id))
    asyncio.run(_setup_database(user_id))

    with TestClient(app) as test_client:
        yield test_client

    # Teardown
    asyncio.run(_clean_database(user_id))
