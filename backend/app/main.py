from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import settings
from app.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await init_db()
    if settings.scheduler_in_web:
        from app.research.scheduler import start_scheduler, stop_scheduler

        await start_scheduler()
        yield
        stop_scheduler()
    else:
        yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix="/api/v1")
# Legacy prefix for the current frontend; removed once it calls /api/v1.
app.include_router(api_router, prefix="/api", include_in_schema=False)
