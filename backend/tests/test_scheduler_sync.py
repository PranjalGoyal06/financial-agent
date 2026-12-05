from __future__ import annotations

import asyncio
from uuid import uuid4

from app.db import AsyncSessionLocal, init_db
from app.models import ResearchScheduleModel, UserModel
from app.research import scheduler as sched
from fastapi.testclient import TestClient
from sqlalchemy import delete


def test_sync_mirrors_schedule_rows_into_jobs() -> None:
    user_id = f"zz-sched-{uuid4().hex[:8]}"

    async def scenario() -> tuple[bool, bool, bool]:
        await init_db()
        async with AsyncSessionLocal() as session:
            session.add(UserModel(id=user_id))
            await session.flush()
            row = ResearchScheduleModel(user_id=user_id, cron_expression="0 7 * * 1-5")
            session.add(row)
            await session.commit()
            schedule_id = row.id
        try:
            await sched.sync_schedules()
            added = sched.scheduler.get_job(schedule_id) is not None
            async with AsyncSessionLocal() as session:
                await session.execute(delete(ResearchScheduleModel).where(ResearchScheduleModel.id == schedule_id))
                await session.commit()
            await sched.sync_schedules()
            removed = sched.scheduler.get_job(schedule_id) is None
            return added, removed, sched.next_fire_time("0 7 * * 1-5") is not None
        finally:
            for job in sched.scheduler.get_jobs():
                job.remove()
            async with AsyncSessionLocal() as session:
                await session.execute(delete(UserModel).where(UserModel.id == user_id))
                await session.commit()

    assert asyncio.run(scenario()) == (True, True, True)


def test_create_schedule_rejects_bad_cron(client: TestClient) -> None:
    res = client.post("/api/v1/research/schedule", params={"cron_expression": "not a cron"})
    assert res.status_code == 422
