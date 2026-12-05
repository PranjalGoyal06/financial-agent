"""Background worker: runs scheduled research outside the web process.

    cd backend && uv run python -m app.worker
"""

from __future__ import annotations

import asyncio
import logging
import signal

from app.db import init_db
from app.research.scheduler import start_scheduler, stop_scheduler

logger = logging.getLogger("app.worker")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    await init_db()
    await start_scheduler()
    logger.info("Worker running; waiting for scheduled research runs (Ctrl+C to stop)")

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await stop.wait()
    stop_scheduler()


if __name__ == "__main__":
    asyncio.run(main())
