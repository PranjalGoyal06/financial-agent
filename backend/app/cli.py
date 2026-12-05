"""Command-line entry points for research runs (system cron, one-off runs, resume).

    cd backend
    uv run python -m app.cli research [--watchlist ID]   # one run, waits for it to finish
    uv run python -m app.cli resume RUN_ID               # continue a failed or cancelled run
    uv run python -m app.cli schedules                   # list schedules and their next run
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from uuid import uuid4

from sqlalchemy import select

from app.config import settings
from app.db import AsyncSessionLocal, init_db
from app.models import ResearchRunModel, ResearchScheduleModel


async def _report(run_id: str) -> int:
    async with AsyncSessionLocal() as session:
        run = await session.get(ResearchRunModel, run_id)
    if run is None:
        print(f"{run_id}: not found")
        return 1
    print(f"{run_id}: {run.status}, {len(run.errors or [])} failed sections")
    for error in run.errors or []:
        print(f"  - {error}")
    return 0 if run.status == "completed" else 1


async def research(watchlist_id: str | None) -> int:
    from app.research.router import _run_research_graph

    await init_db()
    run_id = f"run_{uuid4().hex[:12]}"
    print(f"Starting {run_id}")
    await _run_research_graph(run_id, settings.default_user_id, watchlist_id)
    return await _report(run_id)


async def resume(run_id: str) -> int:
    from app.research.router import _run_research_graph

    await init_db()
    async with AsyncSessionLocal() as session:
        run = await session.get(ResearchRunModel, run_id)
    if run is None:
        print(f"{run_id}: not found")
        return 1
    await _run_research_graph(run_id, run.user_id, run.watchlist_id, resume=True)
    return await _report(run_id)


async def schedules() -> int:
    from app.research.scheduler import next_fire_time

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(ResearchScheduleModel))).scalars().all()
    for row in rows:
        nxt = next_fire_time(row.cron_expression)
        state = "active" if row.is_active else "paused"
        print(f"{row.id}  {row.cron_expression:<15} {state:<7} watchlist={row.watchlist_id or 'holdings'}  next={nxt}")
    if not rows:
        print("No schedules.")
    return 0


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p_research = sub.add_parser("research", help="run one research pass and wait for it")
    p_research.add_argument("--watchlist", default=None, help="watchlist id (default: your holdings)")
    p_resume = sub.add_parser("resume", help="resume a failed or cancelled run from its checkpoint")
    p_resume.add_argument("run_id")
    sub.add_parser("schedules", help="list research schedules")
    args = parser.parse_args()

    if args.command == "research":
        code = asyncio.run(research(args.watchlist))
    elif args.command == "resume":
        code = asyncio.run(resume(args.run_id))
    else:
        code = asyncio.run(schedules())
    raise SystemExit(code)


if __name__ == "__main__":
    main()
