"""Chat titling helpers, lens prompts and the title role's route (no database, no LLM)."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.chat import titles
from app.chat.agent import lens_instructions, system_prompt
from app.config import settings
from app.llm import provider as p


def test_fallback_title_takes_the_first_six_words():
    assert titles.fallback_title("How is my portfolio doing this quarter overall?") == "How is my portfolio doing this…"
    assert titles.fallback_title("RELIANCE outlook") == "RELIANCE outlook"
    assert titles.fallback_title("   ") == "New Chat"


def test_clean_title_strips_quotes_labels_and_punctuation():
    assert titles.clean_title('"TCS vs Infosys margins."\n') == "TCS vs Infosys margins"
    assert titles.clean_title("Title: Banking exposure review") == "Banking exposure review"
    assert titles.clean_title("\n\n**HDFC Bank valuation**\nextra line") == "HDFC Bank valuation"


def _stub_llm(reply: str) -> MagicMock:
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=MagicMock(content=reply))
    return llm


def test_generate_title_uses_the_title_role():
    with patch.object(titles, "model_for_role", return_value=_stub_llm("Infosys valuation check")) as factory:
        title = asyncio.run(titles.generate_title("Is INFY expensive?", "Infosys trades at..."))
    assert title == "Infosys valuation check"
    assert factory.call_args.args[0] == "title"


def test_generate_title_falls_back_when_no_provider_is_configured():
    with patch.object(titles, "model_for_role", side_effect=ValueError("No configured LLM provider")):
        title = asyncio.run(titles.generate_title("Compare TCS and Infosys on margins please", "..."))
    assert title == "Compare TCS and Infosys on margins…"


def test_generate_title_falls_back_on_an_empty_reply():
    with patch.object(titles, "model_for_role", return_value=_stub_llm('""')):
        assert asyncio.run(titles.generate_title("Gold ETF", "...")) == "Gold ETF"


def test_title_role_borrows_the_chat_route(monkeypatch):
    monkeypatch.setattr(settings, "llm_route_title", "")
    monkeypatch.setattr(settings, "llm_route_chat", "gemini")
    assert p.route_for("title") == [p.ModelSpec("gemini", None)]
    monkeypatch.setattr(settings, "llm_route_title", "groq:small")
    assert p.route_for("title") == [p.ModelSpec("groq", "small")]


def test_lens_instructions_cover_each_pick_once():
    assert lens_instructions([]) == ""
    text = lens_instructions(["risk", "valuation", "risk"])
    assert text.startswith("ANALYSIS LENS")
    assert text.count("- Risk:") == 1 and "- Valuation:" in text


def test_system_prompt_appends_lenses_after_the_portfolio():
    plain = system_prompt("No portfolio data available.")
    with_lens = system_prompt("No portfolio data available.", ["news"])
    assert "ANALYSIS LENS" not in plain
    assert with_lens.startswith(plain) and with_lens.rstrip().endswith(lens_instructions(["news"]).rstrip())
