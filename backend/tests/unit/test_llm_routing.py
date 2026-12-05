"""Role-based model routing and the per-run Gemini guard."""
from __future__ import annotations

import asyncio

import pytest
from app.config import settings
from app.llm import provider as p


def test_parse_route_orders_specs_and_models():
    specs = p.parse_route("groq:openai/gpt-oss-120b, gemini")
    assert specs == [p.ModelSpec("groq", "openai/gpt-oss-120b"), p.ModelSpec("gemini", None)]


def test_parse_route_rejects_unknown_provider():
    with pytest.raises(ValueError):
        p.parse_route("openai")


def test_explicit_choice_goes_first_and_is_not_duplicated(monkeypatch):
    monkeypatch.setattr(settings, "llm_route_commands", "groq,gemini")
    monkeypatch.setattr(settings, "groq_api_key", "k")
    monkeypatch.setattr(settings, "gemini_api_key", "k")
    specs = p.resolve_specs("commands", provider="gemini", model="m")
    assert specs == [p.ModelSpec("gemini", "m"), p.ModelSpec("groq", None)]


def test_unconfigured_providers_are_skipped(monkeypatch):
    monkeypatch.setattr(settings, "llm_route_research_cio", "gemini,groq")
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", "k")
    assert [s.provider for s in p.resolve_specs("research_cio")] == ["groq"]


def test_no_configured_provider_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(settings, "llm_route_research_cio", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", None)
    with pytest.raises(ValueError, match="No configured LLM provider"):
        p.resolve_specs("research_cio")


def test_gemini_guard_is_scoped_to_the_run():
    assert p._RUN_GUARD.get() is None
    with p.gemini_run_guard(min_interval_s=0) as guard:
        assert p._RUN_GUARD.get() is guard
        guard.broken = True
    assert p._RUN_GUARD.get() is None  # a broken breaker never leaks into chat or the next run


def test_guard_paces_calls_within_a_run(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "k")
    model = p.get_chat_model(provider="gemini", model="gemini-x")

    async def run():
        with p.gemini_run_guard(min_interval_s=0.2):
            t0 = asyncio.get_running_loop().time()
            await model._before_call()
            await model._before_call()
            return asyncio.get_running_loop().time() - t0

    assert asyncio.run(run()) >= 0.19


def test_broken_guard_short_circuits(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "k")
    model = p.get_chat_model(provider="gemini", model="gemini-x")

    async def run():
        with p.gemini_run_guard(min_interval_s=0) as guard:
            guard.broken = True
            await model._before_call()

    with pytest.raises(p.GeminiCircuitBrokenError):
        asyncio.run(run())


def test_quota_error_trips_the_breaker():
    guard = p.GeminiRunGuard(min_interval_s=0)
    model = p.GuardedChatGoogleGenerativeAI.model_construct(model="gemini-x")
    with pytest.raises(p.GeminiCircuitBrokenError):
        model._on_error(guard, RuntimeError("429 Quota exceeded"))
    assert guard.broken
