"""Scheduled research runs, kept out of the web process.

The ``research_schedules`` table is the source of truth. The web API only
writes rows; the worker (``python -m app.worker``) mirrors them into
APScheduler every minute and runs the research graph itself. Set
``SCHEDULER_IN_WEB=true`` to run the same scheduler inside uvicorn instead
(single-process development).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import ResearchScheduleModel

logger = logging.getLogger(__name__)

SYNC_JOB_ID = "__sync_schedules__"
SYNC_INTERVAL_S = 60

scheduler = AsyncIOScheduler()


def parse_cron(expression: str) -> CronTrigger:
    """Raises ValueError for an invalid five-field cron expression."""
    return CronTrigger.from_crontab(expression)


def next_fire_time(expression: str) -> datetime | None:
    try:
        return parse_cron(expression).get_next_fire_time(None, datetime.now(timezone.utc))
    except ValueError:
        return None


async def run_scheduled(schedule_id: str, user_id: str, watchlist_id: str | None) -> None:
    from app.research.router import _run_research_graph

    run_id = f"run_{uuid4().hex[:12]}"
    logger.info("Scheduled run %s for schedule %s (watchlist %s)", run_id, schedule_id, watchlist_id)
    await _run_research_graph(run_id, user_id, watchlist_id)


async def sync_schedules() -> None:
    """Make APScheduler's jobs match the active rows in research_schedules."""
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(select(ResearchScheduleModel).where(ResearchScheduleModel.is_active.is_(True)))
        ).scalars().all()

    wanted = {row.id: row for row in rows}
    for job in scheduler.get_jobs():
        if job.id != SYNC_JOB_ID and job.id not in wanted:
            scheduler.remove_job(job.id)
            logger.info("Removed schedule job %s", job.id)

    for row in wanted.values():
        job = scheduler.get_job(row.id)
        if job is not None and job.kwargs.get("cron") == row.cron_expression and job.kwargs.get("watchlist_id") == row.watchlist_id:
            continue
        try:
            trigger = parse_cron(row.cron_expression)
        except ValueError as exc:
            logger.error("Schedule %s has an invalid cron %r: %s", row.id, row.cron_expression, exc)
            continue
        scheduler.add_job(
            _run_job,
            trigger,
            id=row.id,
            kwargs={"schedule_id": row.id, "user_id": row.user_id, "watchlist_id": row.watchlist_id, "cron": row.cron_expression},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        logger.info("Scheduled %s with cron %r", row.id, row.cron_expression)


async def _run_job(schedule_id: str, user_id: str, watchlist_id: str | None, cron: str) -> None:
    await run_scheduled(schedule_id, user_id, watchlist_id)


async def start_scheduler() -> None:
    await sync_schedules()
    scheduler.add_job(sync_schedules, "interval", seconds=SYNC_INTERVAL_S, id=SYNC_JOB_ID, replace_existing=True)
    if not scheduler.running:
        scheduler.start()
        logger.info("Research scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
