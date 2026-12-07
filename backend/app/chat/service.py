"""Chat turns: route, run, stream as SSE, and persist to the one chat history.

``chat_messages`` is the only conversation store. Each turn loads the recent
user/assistant messages from it, so free-form chat and slash commands share
the same memory, and the frontend's session view shows exactly what the
agent saw.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

from fastapi import Request
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.agent import build_agent
from app.chat.commands import CARD_NODES, match_command
from app.chat.titles import autotitle
from app.config import settings
from app.llm.provider import default_model
from app.models import ChatMessageModel, ChatSessionModel
from app.portfolio.service import get_portfolio
from app.schemas import ChatRequest

HISTORY_LIMIT = 20
CARD_HISTORY_CHARS = 1500


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, separators=(",", ":"), default=str)
    return f"event: {event}\ndata: {payload}\n\n"


async def build_portfolio_context(session: AsyncSession) -> str:
    """The user's holdings as a markdown table for the system prompt."""
    try:
        data = await get_portfolio(session, user_id=settings.default_user_id)
        holdings = data.get("holdings", [])
    except Exception:
        return "No portfolio data available."

    if not holdings:
        return "No portfolio data available (empty portfolio)."

    lines = [
        "| Ticker | Exchange | Asset | Qty | Avg Cost (₹) | Currency |",
        "|---|---|---|---|---|---|",
    ]
    for h in holdings:
        lines.append(
            f"| {h.get('canonical_ticker', '')} "
            f"| {h.get('exchange', '')} "
            f"| {h.get('asset_class', '')} "
            f"| {h.get('quantity', '')} "
            f"| {h.get('avg_cost', '')} "
            f"| {h.get('currency', '')} |"
        )
    if "realized_pnl" in data:
        lines.append(f"\nRealized P&L: ₹{data['realized_pnl']}")
    return "\n".join(lines)


def tool_output_summary(tool_name: str, output: Any) -> str:
    """A one-line summary of a tool result for the streaming tool card."""
    text = output if isinstance(output, str) else str(output)
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text[:120]
    if not isinstance(parsed, dict):
        return text[:120]

    if tool_name == "get_quote_tool":
        price, pct = parsed.get("price"), parsed.get("day_change_pct")
        if price is not None:
            sign = "+" if (pct or 0) >= 0 else ""
            return f"{parsed.get('ticker', '')}: ₹{price:,.2f} ({sign}{pct or 0:.2f}%)"

    if tool_name == "resolve_asset_tool":
        candidates = parsed.get("candidates", [])
        if candidates:
            return "Resolved → " + ", ".join(c.get("canonical_ticker", "") for c in candidates[:3])
        return "No matching ticker found"

    if tool_name == "get_historical_data_tool":
        pct = parsed.get("pct_change")
        if pct is not None:
            sign = "+" if pct >= 0 else ""
            return f"{parsed.get('ticker', '')} ({parsed.get('period', '')}): {sign}{pct:.2f}%"

    if tool_name == "compute_metrics_tool":
        ret, vol = parsed.get("total_return"), parsed.get("volatility_annualized")
        if ret is not None and vol is not None:
            return f"{parsed.get('ticker', '')} ({parsed.get('period', '')}): return {ret:+.2%}, vol {vol:.2%}"

    return text[:120]


async def ensure_session(session: AsyncSession, thread_id: str) -> None:
    existing = await session.execute(select(ChatSessionModel.id).where(ChatSessionModel.id == thread_id))
    if existing.scalar_one_or_none() is None:
        session.add(ChatSessionModel(id=thread_id, user_id=settings.default_user_id, title="New Chat"))
        await session.commit()


async def load_history(session: AsyncSession, thread_id: str, limit: int = HISTORY_LIMIT) -> list[AnyMessage]:
    """The thread's last ``limit`` user and assistant messages, oldest first."""
    result = await session.execute(
        select(ChatMessageModel)
        .where(ChatMessageModel.session_id == thread_id, ChatMessageModel.role.in_(("user", "assistant")))
        .order_by(ChatMessageModel.created_at.desc())
        .limit(limit)
    )
    history: list[AnyMessage] = []
    for row in reversed(result.scalars().all()):
        if not row.content:
            continue
        history.append(HumanMessage(content=row.content) if row.role == "user" else AIMessage(content=row.content))
    return history


def _chunk_text(chunk: Any) -> str:
    content = getattr(chunk, "content", None)
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return str(content) if content else ""


async def stream_chat_events(
    request: ChatRequest,
    session: AsyncSession,
    raw_request: Request | None = None,
) -> AsyncIterator[str]:
    thread_id = request.thread_id or str(uuid.uuid4())
    await ensure_session(session, thread_id)
    history = await load_history(session, thread_id)

    session.add(ChatMessageModel(id=str(uuid.uuid4()), session_id=thread_id, role="user", content=request.message))
    await session.commit()

    yield sse(
        "run_start",
        {"stage": "chat_response", "user_id": settings.default_user_id, "timestamp": utc_now(), "thread_id": thread_id},
    )

    provider = (request.llm_provider or settings.llm_provider).lower()
    model_name = request.llm_model or default_model(provider) or "unknown"
    messages = [*history, HumanMessage(content=request.message)]
    command = match_command(request.message)

    assistant_content = ""
    tool_calls: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    try:
        if command:
            graph = command.load_graph()
            graph_input: dict[str, Any] = {
                "messages": messages,
                "request_id": str(uuid.uuid4()),
                "llm_provider": provider,
                "llm_model": model_name,
            }
            assistant_content = command.intro + "\n\n"
            yield sse("token", {"token": assistant_content})
        else:
            graph = build_agent(
                await build_portfolio_context(session),
                provider=request.llm_provider,
                model=request.llm_model,
                lenses=request.lenses,
            )
            graph_input = {"messages": messages}

        config = {"configurable": {"thread_id": thread_id, "llm_provider": provider, "llm_model": request.llm_model}}
        async for event in graph.astream_events(graph_input, config, version="v2"):
            if raw_request is not None and await raw_request.is_disconnected():
                break
            kind = event["event"]

            if kind == "on_chat_model_stream" and not command:
                token = _chunk_text(event["data"]["chunk"])
                if token:
                    assistant_content += token
                    yield sse("token", {"token": token})

            elif kind == "on_tool_start":
                name = event.get("name", "tool")
                tool_input = event["data"].get("input", {})
                tool_calls.append({"name": name, "input": tool_input, "id": event.get("run_id")})
                yield sse(
                    "tool_call",
                    {"name": name, "status": "running", "summary": f"Calling {name.replace('_tool', '')}…", "input": tool_input},
                )

            elif kind == "on_tool_end":
                name = event.get("name", "tool")
                output = event["data"].get("output", "")
                raw = getattr(output, "content", str(output))
                failed = getattr(output, "status", None) == "error"
                yield sse(
                    "tool_result",
                    {"name": name, "status": "failed" if failed else "done", "summary": tool_output_summary(name, raw), "output": raw},
                )
                session.add(
                    ChatMessageModel(
                        id=str(uuid.uuid4()), session_id=thread_id, role="tool",
                        content=raw, tool_name=name, tool_call_id=event.get("run_id"),
                    )
                )
                await session.commit()

            elif kind == "on_chain_end" and event.get("name") in CARD_NODES:
                output = event.get("data", {}).get("output", {})
                if not isinstance(output, dict):
                    continue
                if output.get("error"):
                    assistant_content += output["error"]
                    yield sse("error", {"message": output["error"]})
                elif output.get("envelope"):
                    envelope = output["envelope"]
                    payload = envelope.model_dump(mode="json") if hasattr(envelope, "model_dump") else envelope
                    cards.append(payload)
                    # Keep a compact copy in the text history so follow-up turns can refer to it.
                    summary = json.dumps(payload.get("payload", payload), default=str)[:CARD_HISTORY_CHARS]
                    assistant_content += f"\n[{payload.get('command', 'card')} card] {summary}"
                    yield sse("card_render", payload)

        session.add(
            ChatMessageModel(
                id=str(uuid.uuid4()), session_id=thread_id, role="assistant",
                content=assistant_content,
                tool_calls={"calls": tool_calls} if tool_calls else None,
                blocks_json=cards or None,
            )
        )
        chat_session = await session.get(ChatSessionModel, thread_id)
        if chat_session is not None:
            chat_session.updated_at = datetime.now(timezone.utc)
        await session.commit()

        if assistant_content.strip():
            title = await autotitle(session, thread_id, request.message, assistant_content)
            if title:
                yield sse("session_title", {"thread_id": thread_id, "title": title})
    except Exception as exc:
        yield sse("error", {"message": f"Agent error: {exc}"})

    yield sse(
        "final",
        {"provider": provider, "model": model_name, "timestamp": utc_now()},
    )
