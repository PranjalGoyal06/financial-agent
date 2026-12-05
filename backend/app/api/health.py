from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.schemas import ChatHealthResponse, ServiceStatus

router = APIRouter(tags=["health"])

HEALTH_CACHE_TTL = 10.0
_cache: dict[str, Any] = {"status": "healthy", "checks": {}, "timestamp": 0.0}


def _safe_error(exc: Exception) -> str:
    """Describe a failed health check without echoing URLs, headers or secrets."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, ValueError):
        return str(exc)
    return type(exc).__name__


async def _timed(check, **extra: Any) -> ServiceStatus:
    t0 = time.perf_counter()
    try:
        await check()
        return ServiceStatus(ok=True, latency_ms=round((time.perf_counter() - t0) * 1000, 2), **extra)
    except Exception as exc:
        return ServiceStatus(
            ok=False, latency_ms=round((time.perf_counter() - t0) * 1000, 2), message=_safe_error(exc), **extra
        )


async def _check_llm(provider: str) -> None:
    async with httpx.AsyncClient(timeout=2.0) as client:
        if provider == "groq":
            if not settings.groq_api_key:
                raise ValueError("Groq API key not set")
            res = await client.get(
                "https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {settings.groq_api_key}"}
            )
        elif provider == "gemini":
            if not settings.gemini_api_key:
                raise ValueError("Gemini API key not set")
            res = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": settings.gemini_api_key},
            )
        elif provider == "ollama_cloud":
            if not settings.ollama_cloud_base_url:
                raise ValueError("Ollama Cloud base URL not set")
            res = await client.get(f"{settings.ollama_cloud_base_url}/api/tags")
        elif provider == "ollama":
            res = await client.get(f"{settings.ollama_base_url}/api/tags")
        else:
            raise ValueError("Unknown provider")
        res.raise_for_status()


@router.get("/health", response_model=ChatHealthResponse)
async def health(session: AsyncSession = Depends(get_session)) -> ChatHealthResponse:
    now = time.time()
    if now - _cache["timestamp"] >= HEALTH_CACHE_TTL or not _cache["checks"]:
        provider = settings.llm_provider.lower()

        async def db() -> None:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)

        async def chroma() -> None:
            async with httpx.AsyncClient(timeout=2.0) as client:
                res = await client.get(f"http://{settings.chroma_host}:{settings.chroma_port}/api/v1/heartbeat")
                res.raise_for_status()

        checks = {
            "database": await _timed(db),
            "chroma": await _timed(chroma),
            "llm_provider": await _timed(lambda: _check_llm(provider), provider=provider),
        }
        if not checks["database"].ok or not checks["llm_provider"].ok:
            status = "unhealthy"
        elif not checks["chroma"].ok:
            status = "degraded"
        else:
            status = "healthy"
        _cache.update(status=status, checks=checks, timestamp=now)

    return ChatHealthResponse(
        status=_cache["status"], user_id=settings.default_user_id, runtime="chat", checks=_cache["checks"]
    )
