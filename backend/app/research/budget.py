"""A per-run cap on LLM calls and wall-clock time.

The run's budget rides in a contextvar and is enforced by a callback handler
on the graph's config, so every model call inside the run (fallbacks and
citation repairs included) is counted without the nodes knowing about it.
Once spent, further LLM calls raise ``BudgetExceededError``; the node that
hit it records a failed section and the per-ticker fan-out skips the
tickers it has not started.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler


class BudgetExceededError(RuntimeError):
    pass


@dataclass
class ResearchBudget:
    max_llm_calls: int
    max_seconds: float
    llm_calls: int = 0
    started: float = field(default_factory=time.monotonic)

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self.started

    def exhausted_reason(self) -> str | None:
        if self.llm_calls >= self.max_llm_calls:
            return f"LLM call budget of {self.max_llm_calls} spent"
        if self.elapsed_s >= self.max_seconds:
            return f"time budget of {self.max_seconds / 60:.0f} minutes spent"
        return None

    def charge(self) -> None:
        reason = self.exhausted_reason()
        if reason:
            raise BudgetExceededError(f"Research budget exhausted: {reason}.")
        self.llm_calls += 1

    def usage(self) -> dict[str, Any]:
        return {
            "llm_calls": self.llm_calls,
            "max_llm_calls": self.max_llm_calls,
            "elapsed_s": round(self.elapsed_s, 1),
            "max_seconds": self.max_seconds,
        }


class BudgetCallback(BaseCallbackHandler):
    """Charges the budget at the start of every chat-model or LLM call."""

    raise_error = True
    run_inline = True

    def __init__(self, budget: ResearchBudget) -> None:
        self.budget = budget

    def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        self.budget.charge()

    def on_llm_start(self, *args: Any, **kwargs: Any) -> None:
        self.budget.charge()


_BUDGET: ContextVar[ResearchBudget | None] = ContextVar("research_budget", default=None)


def current_budget() -> ResearchBudget | None:
    return _BUDGET.get()


@contextmanager
def research_budget(max_llm_calls: int, max_minutes: float) -> Iterator[ResearchBudget]:
    budget = ResearchBudget(max_llm_calls=max_llm_calls, max_seconds=max_minutes * 60)
    token = _BUDGET.set(budget)
    try:
        yield budget
    finally:
        _BUDGET.reset(token)
