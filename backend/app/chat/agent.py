"""The free-form chat agent: a ReAct loop over AGENT_TOOLS."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_core.messages.utils import count_tokens_approximately, trim_messages
from langgraph.prebuilt import ToolNode, create_react_agent

from app import prompts
from app.chat.tools import AGENT_TOOLS
from app.llm.provider import get_chat_model

HISTORY_TOKEN_BUDGET = 8000


class SequentialToolNode(ToolNode):
    """A ToolNode that runs one tool call at a time, in the order the model emitted them.

    This avoids race conditions and out-of-order tool cards in the streaming UI.
    ToolNode starts every call's coroutine in list order, and asyncio.Lock wakes
    waiters first-in first-out, so the lock serialises calls in emission order
    without copying ToolNode's private dispatch logic.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._sync_lock = threading.Lock()
        self._async_lock: asyncio.Lock | None = None

    def _run_one(self, *args: Any, **kwargs: Any) -> Any:
        with self._sync_lock:
            return super()._run_one(*args, **kwargs)

    async def _arun_one(self, *args: Any, **kwargs: Any) -> Any:
        if self._async_lock is None:
            self._async_lock = asyncio.Lock()
        async with self._async_lock:
            return await super()._arun_one(*args, **kwargs)


def lens_instructions(lenses: Sequence[str]) -> str:
    """The prompt section for the lenses the user picked, or "" for none."""
    picked = list(dict.fromkeys(lenses))
    if not picked:
        return ""
    return prompts.render("chat/lenses", lenses="\n".join(prompts.load(f"chat/lens/{lens}") for lens in picked))


def system_prompt(portfolio_context: str, lenses: Sequence[str] = ()) -> str:
    text = prompts.render("chat/system", portfolio_context=portfolio_context)
    extra = lens_instructions(lenses)
    return f"{text}\n\n{extra}" if extra else text


def _prompt(portfolio_context: str, lenses: Sequence[str] = ()):
    system = SystemMessage(content=system_prompt(portfolio_context, lenses))

    def build(state: dict) -> list[AnyMessage]:
        trimmed = trim_messages(
            state["messages"],
            max_tokens=HISTORY_TOKEN_BUDGET,
            strategy="last",
            token_counter=count_tokens_approximately,
            include_system=True,
            start_on="human",
        )
        return [system, *trimmed]

    return build


def build_agent(
    portfolio_context: str,
    provider: str | None = None,
    model: str | None = None,
    lenses: Sequence[str] = (),
) -> Any:
    """Compile the ReAct agent for one request.

    Built per request so the system prompt carries the current portfolio. The
    conversation history comes from chat_messages (see chat.service), so the
    agent needs no checkpointer.
    """
    llm = get_chat_model(temperature=0.1, streaming=True, provider=provider, model=model)
    return create_react_agent(
        llm,
        tools=SequentialToolNode(AGENT_TOOLS),
        prompt=_prompt(portfolio_context, lenses),
        version="v1",
    )
