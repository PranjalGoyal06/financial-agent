"""Background worker: runs scheduled research outside the web process.

    cd backend && uv run python -m app.worker
"""

from __future__ import annotations

import asyncio
import logging
import signal
from pathlib import Path

from app.config import settings
from app.db import init_db
from app.research.scheduler import scheduler, start_scheduler, stop_scheduler

logger = logging.getLogger("app.worker")

HEARTBEAT_INTERVAL_S = 30


async def _heartbeat(path: Path) -> None:
    """Touch ``path`` while the scheduler is running, for container healthchecks."""
    while True:
        if scheduler.running:
            path.touch()
        await asyncio.sleep(HEARTBEAT_INTERVAL_S)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    await init_db()
    await start_scheduler()
    heartbeat = None
    if settings.worker_heartbeat_file:
        heartbeat = asyncio.create_task(_heartbeat(Path(settings.worker_heartbeat_file)))
    logger.info("Worker running; waiting for scheduled research runs (Ctrl+C to stop)")

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await stop.wait()
    if heartbeat is not None:
        heartbeat.cancel()
    stop_scheduler()


if __name__ == "__main__":
    asyncio.run(main())
