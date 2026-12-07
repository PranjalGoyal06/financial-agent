"""Chat titles: one cheap LLM call after the first reply, with a plain-text fallback.

A title the user set is never overwritten: ``title_source`` is "default" until
the first reply titles the session ("auto"), and "user" once it is renamed.
"""

from __future__ import annotations

import asyncio
import logging
import re

from langchain_core.messages import HumanMessage
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app import prompts
from app.llm.provider import model_for_role
from app.models import ChatSessionModel

logger = logging.getLogger(__name__)

FALLBACK_WORDS = 6
MAX_TITLE_CHARS = 80
TITLE_TIMEOUT_S = 8.0
CONTEXT_CHARS = 1200


def fallback_title(message: str, words: int = FALLBACK_WORDS) -> str:
    """The first few words of the user's message."""
    parts = message.split()
    title = " ".join(parts[:words])
    if len(parts) > words:
        title += "…"
    return title[:MAX_TITLE_CHARS] or "New Chat"


def clean_title(raw: str) -> str:
    """First line of a model reply, without quotes, a "Title:" label or trailing punctuation."""
    line = next((ln for ln in raw.strip().splitlines() if ln.strip()), "")
    line = re.sub(r"^\s*(title\s*:)\s*", "", line, flags=re.IGNORECASE)
    line = line.strip().strip("\"'`*#").strip().rstrip(".!:;,")
    return line[:MAX_TITLE_CHARS].strip()


async def generate_title(user_message: str, assistant_message: str) -> str:
    """A short title from the first exchange, or the fallback if no model answers."""
    try:
        llm = model_for_role("title", temperature=0.2)
        prompt = prompts.render(
            "chat/title",
            user_message=user_message[:CONTEXT_CHARS],
            assistant_message=assistant_message[:CONTEXT_CHARS],
        )
        reply = await asyncio.wait_for(llm.ainvoke([HumanMessage(content=prompt)]), TITLE_TIMEOUT_S)
        content = reply.content if isinstance(reply.content, str) else str(reply.content)
        title = clean_title(content)
        if title:
            return title
    except Exception as exc:  # no provider configured, timeout, quota: fall back quietly
        logger.info("Chat title call failed, using the fallback: %s", exc)
    return fallback_title(user_message)


async def autotitle(session: AsyncSession, thread_id: str, user_message: str, assistant_message: str) -> str | None:
    """Title an untitled session; returns the new title, or None if it already had one."""
    current = await session.get(ChatSessionModel, thread_id)
    if current is None or current.title_source != "default":
        return None
    title = await generate_title(user_message, assistant_message)
    # Conditional write: a rename that lands while the title call runs wins.
    result = await session.execute(
        update(ChatSessionModel)
        .where(ChatSessionModel.id == thread_id, ChatSessionModel.title_source == "default")
        .values(title=title, title_source="auto")
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    return title if result.rowcount else None
