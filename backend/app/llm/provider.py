"""Chat-model construction and role-based model routing.

Call sites ask for a *role* ("research_analysis", "commands", ...) rather than
naming providers. The role → provider/model table lives in settings, so moving a
workload to another provider is a config change, not a code change.
"""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Iterator, Literal, Type, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama
from pydantic import BaseModel

from app.config import settings

T = TypeVar("T", bound=BaseModel)
Role = Literal["chat", "title", "commands", "research_light", "research_analysis", "research_cio"]

# Roles with no route of their own borrow another role's route before the global default.
_ROLE_FALLBACK: dict[str, str] = {"title": "chat"}

logger = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = ("groq", "gemini", "ollama", "ollama_cloud")

_LOCAL_LLM_SEMAPHORE = asyncio.Semaphore(2)


# ── Per-run Gemini guard ───────────────────────────────────────────────────────


class GeminiCircuitBrokenError(Exception):
    """Raised when Gemini calls are disabled for the remainder of a research run."""


@dataclass
class GeminiRunGuard:
    """Pacing and a one-strike circuit breaker, scoped to a single research run.

    Installed with ``gemini_run_guard()`` around a run. Outside a guard (chat,
    slash commands) Gemini calls are neither paced nor short-circuited.
    """

    min_interval_s: float
    last_call: float = 0.0
    broken: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


_RUN_GUARD: ContextVar[GeminiRunGuard | None] = ContextVar("gemini_run_guard", default=None)


@contextmanager
def gemini_run_guard(min_interval_s: float | None = None) -> Iterator[GeminiRunGuard]:
    guard = GeminiRunGuard(
        min_interval_s=settings.gemini_research_min_interval_s if min_interval_s is None else min_interval_s
    )
    token = _RUN_GUARD.set(guard)
    try:
        yield guard
    finally:
        _RUN_GUARD.reset(token)


def _is_quota_error(exc: Exception) -> bool:
    msg = str(exc)
    return "429" in msg or "Quota exceeded" in msg or "ResourceExhausted" in msg


class GuardedChatGoogleGenerativeAI(ChatGoogleGenerativeAI):
    """Gemini client that honours the current run's GeminiRunGuard, if any."""

    async def _before_call(self) -> GeminiRunGuard | None:
        guard = _RUN_GUARD.get()
        if guard is None:
            return None
        if guard.broken:
            raise GeminiCircuitBrokenError(f"Gemini disabled for this run after a quota error (model '{self.model}').")
        if guard.min_interval_s > 0:
            async with guard.lock:
                wait = guard.min_interval_s - (time.monotonic() - guard.last_call)
                if guard.last_call and wait > 0:
                    await asyncio.sleep(wait)
                guard.last_call = time.monotonic()
        return guard

    def _on_error(self, guard: GeminiRunGuard | None, exc: Exception) -> None:
        if guard is not None and _is_quota_error(exc):
            guard.broken = True
            logger.warning("Gemini quota hit; disabling Gemini for the rest of this run.")
            raise GeminiCircuitBrokenError(f"Quota exceeded for model '{self.model}'.") from exc

    async def _agenerate(self, *args: Any, **kwargs: Any) -> Any:
        guard = await self._before_call()
        try:
            return await super()._agenerate(*args, **kwargs)
        except Exception as exc:
            self._on_error(guard, exc)
            raise

    async def _astream(self, *args: Any, **kwargs: Any) -> Any:
        guard = await self._before_call()
        try:
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk
        except Exception as exc:
            self._on_error(guard, exc)
            raise


class ThrottledChatOllama(ChatOllama):
    """ChatOllama with a process-wide cap on concurrent local inference."""

    async def _agenerate(self, *args: Any, **kwargs: Any) -> Any:
        async with _LOCAL_LLM_SEMAPHORE:
            return await super()._agenerate(*args, **kwargs)

    async def _astream(self, *args: Any, **kwargs: Any) -> Any:
        async with _LOCAL_LLM_SEMAPHORE:
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk


# ── Routing ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str | None = None


def parse_route(route: str) -> list[ModelSpec]:
    """Parse "groq:openai/gpt-oss-120b, gemini" into ordered ModelSpecs."""
    specs = []
    for entry in (e.strip() for e in route.split(",")):
        if not entry:
            continue
        provider, _, model = entry.partition(":")
        provider = provider.strip().lower()
        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unknown LLM provider {provider!r} in route {route!r}.")
        specs.append(ModelSpec(provider, model.strip() or None))
    return specs


def route_for(role: Role) -> list[ModelSpec]:
    route = getattr(settings, f"llm_route_{role}", "")
    if not route and role in _ROLE_FALLBACK:
        route = getattr(settings, f"llm_route_{_ROLE_FALLBACK[role]}", "")
    route = route or settings.llm_provider
    return parse_route(route)


def default_model(provider: str) -> str | None:
    return {
        "groq": settings.groq_model,
        "gemini": settings.gemini_model,
        "ollama": settings.ollama_model,
        "ollama_cloud": settings.ollama_cloud_model,
    }.get(provider)


def provider_models(provider: str) -> list[str]:
    """Models offered for a provider: its default first, then LLM_MODELS_<PROVIDER>."""
    extra = getattr(settings, f"llm_models_{provider}", "") or ""
    models = [default_model(provider), *(m.strip() for m in extra.split(","))]
    return list(dict.fromkeys(m for m in models if m))


def is_provider_configured(provider: str) -> bool:
    return _is_configured(ModelSpec(provider))


def _is_configured(spec: ModelSpec) -> bool:
    if spec.provider == "groq":
        return bool(settings.groq_api_key)
    if spec.provider == "gemini":
        return bool(settings.gemini_api_key)
    if spec.provider == "ollama_cloud":
        return bool(settings.ollama_cloud_base_url)
    return True


def resolve_specs(
    role: Role, provider: str | None = None, model: str | None = None
) -> list[ModelSpec]:
    """The role's route, with an explicit provider/model (e.g. the user's pick) first.

    Unconfigured providers (no key) are skipped so a missing key degrades to the
    next fallback instead of failing the request.
    """
    specs = route_for(role)
    if provider:
        explicit = ModelSpec(provider.lower(), model)
        specs = [explicit] + [s for s in specs if s.provider != explicit.provider]
    usable = [s for s in specs if _is_configured(s)]
    if not usable:
        raise ValueError(f"No configured LLM provider for role {role!r}; check your API keys in .env.")
    return usable


# ── Construction ───────────────────────────────────────────────────────────────


def get_chat_model(
    temperature: float = 0.1,
    streaming: bool = False,
    provider: str | None = None,
    model: str | None = None,
) -> BaseChatModel:
    """Build one chat model client. Prefer ``model_for_role`` in new code."""
    resolved = (provider or settings.llm_provider).lower()

    if resolved == "groq":
        target = model or default_model("groq")
        if not settings.groq_api_key or not target:
            raise ValueError("Groq is not configured. Set GROQ_API_KEY and GROQ_MODEL in .env.")
        return ChatGroq(api_key=settings.groq_api_key, model=target, temperature=temperature, streaming=streaming)

    if resolved == "gemini":
        target = model or settings.gemini_model
        if not settings.gemini_api_key or not target:
            raise ValueError("Gemini is not configured. Set GEMINI_API_KEY and GEMINI_MODEL in .env.")
        extra: dict[str, Any] = {}
        if "thinking" in target.lower() or "pro" in target.lower():
            extra.update(thinking_budget=0, include_thoughts=False)
        return GuardedChatGoogleGenerativeAI(
            api_key=settings.gemini_api_key, model=target, temperature=temperature,
            streaming=streaming, max_retries=1, **extra,
        )

    if resolved == "ollama":
        return ThrottledChatOllama(
            base_url=settings.ollama_base_url, model=model or settings.ollama_model, temperature=temperature
        )

    if resolved == "ollama_cloud":
        target = model or settings.ollama_cloud_model
        if not settings.ollama_cloud_base_url or not target:
            raise ValueError("Ollama Cloud is not configured. Set OLLAMA_CLOUD_BASE_URL and OLLAMA_CLOUD_MODEL.")
        headers = {"Authorization": f"Bearer {settings.ollama_cloud_api_key}"} if settings.ollama_cloud_api_key else None
        return ChatOllama(
            base_url=settings.ollama_cloud_base_url, model=target, temperature=temperature,
            headers=headers, max_retries=3,
        )

    raise ValueError(f"Unknown LLM provider {resolved!r}. Supported: {', '.join(SUPPORTED_PROVIDERS)}.")


def model_for_role(
    role: Role,
    *,
    temperature: float = 0.1,
    streaming: bool = False,
    provider: str | None = None,
    model: str | None = None,
) -> Runnable:
    """Chat model for a role, with the route's fallbacks attached."""
    specs = resolve_specs(role, provider, model)
    primary, *rest = [get_chat_model(temperature, streaming, s.provider, s.model) for s in specs]
    return primary.with_fallbacks(rest) if rest else primary


def _structured_method(provider: str) -> str:
    return "json_mode" if provider == "gemini" else "function_calling"


def structured_for_role(
    schema: Type[T],
    role: Role,
    *,
    temperature: float = 0.0,
    provider: str | None = None,
    model: str | None = None,
) -> Runnable[Any, T]:
    """Structured-output model for a role, with the route's fallbacks attached."""
    runnables = [
        get_chat_model(temperature, False, s.provider, s.model).with_structured_output(
            schema, method=_structured_method(s.provider)
        )
        for s in resolve_specs(role, provider, model)
    ]
    primary, *rest = runnables
    return primary.with_fallbacks(rest) if rest else primary


def get_structured_model(
    schema: Type[T],
    temperature: float = 0.0,
    provider: str | None = None,
    model: str | None = None,
    fallback_provider: str | None = None,
    fallback_model: str | None = None,
    method: Literal["function_calling", "json_mode"] | None = None,
) -> Runnable[Any, T]:
    """Explicit provider + optional fallback. Kept for callers not yet on roles."""
    resolved = (provider or settings.llm_provider).lower()
    runnable = get_chat_model(temperature, False, provider, model).with_structured_output(
        schema, method=method or _structured_method(resolved)
    )
    if fallback_provider:
        fb = get_chat_model(temperature, False, fallback_provider, fallback_model).with_structured_output(
            schema, method=method or _structured_method(fallback_provider.lower())
        )
        runnable = runnable.with_fallbacks([fb])
    return runnable
