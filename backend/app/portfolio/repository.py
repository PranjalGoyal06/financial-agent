"""Database access for portfolios, holdings and per-ticker research verdicts."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.instruments.identity import to_symbol
from app.models import Artifact, HoldingModel, PortfolioModel, UserModel


async def ensure_default_portfolio(session: AsyncSession, user_id: str) -> PortfolioModel:
    if await session.get(UserModel, user_id) is None:
        session.add(UserModel(id=user_id))
        await session.flush()

    result = await session.execute(select(PortfolioModel).where(PortfolioModel.user_id == user_id).limit(1))
    portfolio = result.scalar_one_or_none()
    if portfolio is None:
        portfolio = PortfolioModel(user_id=user_id, name="Default Portfolio")
        session.add(portfolio)
        await session.flush()
    return portfolio


async def list_holdings(session: AsyncSession, portfolio_id: str) -> list[HoldingModel]:
    result = await session.execute(
        select(HoldingModel)
        .where(HoldingModel.portfolio_id == portfolio_id)
        .order_by(HoldingModel.created_at, HoldingModel.canonical_ticker)
    )
    return list(result.scalars())


async def delete_holdings(session: AsyncSession, portfolio_id: str) -> None:
    await session.execute(delete(HoldingModel).where(HoldingModel.portfolio_id == portfolio_id))


async def held_tickers(session: AsyncSession, user_id: str) -> list[str]:
    """Every symbol the user holds, across portfolios, sorted."""
    result = await session.execute(
        select(HoldingModel.canonical_ticker)
        .join(PortfolioModel, HoldingModel.portfolio_id == PortfolioModel.id)
        .where(PortfolioModel.user_id == user_id)
    )
    return sorted({row[0] for row in result.all() if row[0]})


async def latest_ticker_artifact(session: AsyncSession, ticker: str) -> Artifact | None:
    result = await session.execute(
        select(Artifact).where(Artifact.ticker == to_symbol(ticker)).order_by(Artifact.created_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()
