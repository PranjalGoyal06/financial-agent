"""Slash commands: the one place a chat message is routed to a command graph."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SlashCommand:
    prefix: str
    intro: str
    load_graph: Callable[[], Any]


def _compare() -> Any:
    from app.compare.graph import compare_agent

    return compare_agent


def _create_artifact() -> Any:
    from app.create_artifact.graph import create_artifact_graph

    return create_artifact_graph


def _recommend() -> Any:
    from app.recommend.graph import recommend_agent

    return recommend_agent


COMMANDS: tuple[SlashCommand, ...] = (
    SlashCommand("/compare", "Sure! Let me fetch the market data to compare those for you.", _compare),
    SlashCommand("/create-artifact", "I'll create that artifact for you right away.", _create_artifact),
    SlashCommand("/recommend", "Synthesizing a live recommendation for you...", _recommend),
)

# Nodes whose output may carry a card envelope or a user-facing error.
CARD_NODES = frozenset(
    {"parse_input", "fetch_data", "generate_comparison", "generate_card", "audit_persist", "render_card"}
)


def match_command(message: str) -> SlashCommand | None:
    text = message.strip()
    for command in COMMANDS:
        if text == command.prefix or text.startswith(command.prefix + " "):
            return command
    return None
