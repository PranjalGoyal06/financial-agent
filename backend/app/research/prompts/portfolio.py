from __future__ import annotations

import json

from app import prompts
from app.evidence.schemas import EvidencePack
from app.research.prompts import format_evidence_pack

SYSTEM_PROMPT = prompts.load("research/portfolio_system")

USER_TEMPLATE = prompts.load("research/portfolio_user")


def get_portfolio_messages(
    macro_outlook: str,
    macro_drivers: list[str],
    sector_outlines: dict[str, dict[str, str]],
    ticker_recs: dict[str, dict],
    correlation_matrix: dict[str, dict[str, float | None]],
    pack: EvidencePack,
    drift_reports: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Return the system and user messages for the Portfolio Synthesis node."""
    formatted_evidence = format_evidence_pack(pack)
    
    # Format sub-structures for readability in prompt
    sector_outlines_str = "\n".join(
        f"- Sector: {sec}\n  Outlook: {data.get('outlook')}\n  Analysis: {data.get('analysis_markdown')}"
        for sec, data in sector_outlines.items()
    )
    
    ticker_recs_str = "\n".join(
        f"- Ticker: {tick}\n  Recommendation: {data.get('recommendation')}\n  Confidence: {data.get('confidence_score')}/100\n  Rationale: {data.get('rationale')}"
        for tick, data in ticker_recs.items()
    )

    drift_str = "\n".join(f"- {tick}: {text}" for tick, text in (drift_reports or {}).items()) or "None."

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": USER_TEMPLATE.format(
                macro_outlook=macro_outlook,
                macro_drivers=str(macro_drivers),
                sector_outlines=sector_outlines_str,
                ticker_recommendations=ticker_recs_str,
                correlation_matrix=json.dumps(correlation_matrix, indent=2),
                formatted_evidence=formatted_evidence,
                drift_reports=drift_str,
            ),
        },
    ]
