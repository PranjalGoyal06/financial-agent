"""Canonical instrument identity.

Every instrument in the system is identified by its Yahoo Finance symbol:
``RELIANCE.NS`` (NSE), ``RELIANCE.BO`` (BSE) or ``^NSEI`` (index). Holdings,
watchlist items, instruments and artifacts all store this symbol, so the same
stock can never appear under two spellings. ``to_symbol`` is the only function
that turns user or broker input into a symbol.
"""
from __future__ import annotations

from typing import Literal

Exchange = Literal["NSE", "BSE", "INDEX"]

EXCHANGE_SUFFIX: dict[str, str] = {"NSE": ".NS", "BSE": ".BO"}
SUFFIX_EXCHANGE: dict[str, Exchange] = {".NS": "NSE", ".BO": "BSE"}

# Renamed or demerged listings, keyed by the old bare ticker.
RENAMES: dict[str, str] = {
    "TATAMOTORS": "TMPV",
    "GOLD1": "GOLDBEES",
}


def _split(symbol: str) -> tuple[str, str]:
    for suffix in SUFFIX_EXCHANGE:
        if symbol.endswith(suffix):
            return symbol[: -len(suffix)], suffix
    return symbol, ""


def to_symbol(raw: str, exchange: str | None = None) -> str:
    """Canonical symbol for user, broker or model input.

    ``"reliance"`` → ``RELIANCE.NS``; ``("RELIANCE", "BSE")`` → ``RELIANCE.BO``;
    ``"TATAMOTORS.BO"`` → ``TMPV.BO``; ``"^nsei"`` → ``^NSEI``. An explicit
    suffix wins over ``exchange``; with neither, NSE is assumed.
    """
    cleaned = raw.strip().upper().lstrip("$@")
    if not cleaned:
        raise ValueError("Empty ticker.")
    if cleaned.startswith("^"):
        return cleaned
    base, suffix = _split(cleaned)
    if not suffix:
        suffix = EXCHANGE_SUFFIX.get((exchange or "NSE").upper(), ".NS")
    return f"{RENAMES.get(base, base)}{suffix}"


def base_ticker(symbol: str) -> str:
    """Display form without the exchange suffix: ``RELIANCE.NS`` → ``RELIANCE``."""
    return _split(symbol.upper())[0]


def exchange_of(symbol: str) -> Exchange:
    if symbol.startswith("^"):
        return "INDEX"
    return SUFFIX_EXCHANGE.get(_split(symbol.upper())[1], "NSE")
