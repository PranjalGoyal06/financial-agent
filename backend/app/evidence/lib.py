from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.evidence.schemas import EvidencePack

"""Evidence & Compliance validation library — Layer 2 / deterministic rules.

Includes:
  - Data freshness & staleness auditing
  - Citation validation against an EvidencePack
  - Evidence sufficiency score calculation (0–100)
  - Scenario expected value calculation & stress testing price shocks
  - Compliance audit logging using python's `logging` module (`paisa.compliance.audit`)
"""




audit_logger = logging.getLogger("paisa.compliance.audit")


class CitationValidationResult(BaseModel):
    is_valid: bool
    total_citations: int
    valid_citations: list[str]
    invalid_citations: list[str]
    hallucinated_ids: list[str]


class SufficiencyResult(BaseModel):
    score: int = Field(ge=0, le=100)
    item_count: int
    news_count: int
    market_data_count: int
    computed_metric_count: int
    has_stale_items: bool
    is_sufficient: bool  # score >= threshold






# ── 1. Freshness Audit & Logging ─────────────────────────────────────────────



def log_compliance_event(
    event_type: str,
    target: str,
    details: dict,
    status: Literal["PASSED", "WARNING", "FAILED"] = "PASSED",
) -> None:
    """Log a compliance audit event in a structured format."""
    audit_logger.info(
        "Compliance Event | event_type=%s target=%s status=%s details=%s",
        event_type,
        target,
        status,
        details,
    )


# ── 2. Citation Validation ───────────────────────────────────────────────────

# One bracket group, [..] or 【..】 (some models such as gpt-oss emit the
# latter), holding one or more comma-separated ids: [a], [a, b], 【a,b】.
_CITATION_GROUP = re.compile(r"[\[【]([A-Za-z0-9_\-]+(?:\s*,\s*[A-Za-z0-9_\-]+)*)[\]】]")


def extract_citations(text: str) -> list[str]:
    """Every cited id in ``text``, in order; grouped citations count once per id."""
    ids: list[str] = []
    for group in _CITATION_GROUP.findall(text or ""):
        ids.extend(part.strip() for part in group.split(","))
    return ids


def validate_citations(
    text: str,
    pack: EvidencePack,
) -> CitationValidationResult:
    """Extract citations (e.g., [news_001], [mkt_002]) from text and validate against pack."""
    unique_citations = list(dict.fromkeys(extract_citations(text)))
    
    valid_ids = pack.item_ids
    valid_citations = []
    invalid_citations = []
    
    for cid in unique_citations:
        if cid in valid_ids:
            valid_citations.append(cid)
        else:
            invalid_citations.append(cid)
            
    is_valid = len(invalid_citations) == 0
    
    log_compliance_event(
        event_type="CITATION_VALIDATION",
        target=pack.target,
        details={
            "total": len(unique_citations),
            "valid_count": len(valid_citations),
            "invalid_count": len(invalid_citations),
            "invalid_ids": invalid_citations,
        },
        status="PASSED" if is_valid else "WARNING",
    )
    
    return CitationValidationResult(
        is_valid=is_valid,
        total_citations=len(unique_citations),
        valid_citations=valid_citations,
        invalid_citations=invalid_citations,
        hallucinated_ids=invalid_citations,
    )


# ── 3. Evidence Sufficiency Score ────────────────────────────────────────────

def compute_evidence_sufficiency_score(
    pack: EvidencePack,
    min_items: int = 3,
    min_news: int = 1,
    min_market_data: int = 1,
) -> SufficiencyResult:
    """Compute a score (0-100) reflecting how complete the evidence pack is."""
    item_count = len(pack.items)
    news_count = sum(1 for i in pack.items if i.type == "news")
    market_data_count = sum(1 for i in pack.items if i.type == "market_data")
    computed_count = sum(1 for i in pack.items if i.type == "computed_metric")
    has_stale = any(i.freshness == "stale" for i in pack.items)
    
    score = 0
    # Quantity score (up to 40 pts)
    score += min(40, item_count * 10)
    
    # Diversity score (up to 40 pts)
    if news_count >= min_news:
        score += 15
    if market_data_count >= min_market_data:
        score += 15
    if computed_count >= 1:
        score += 10
        
    # Freshness penalty / bonus (up to 20 pts)
    if not has_stale and item_count > 0:
        score += 20
    elif has_stale:
        score = max(0, score - 15)
        
    score = min(100, max(0, score))
    is_sufficient = (
        score >= 50 and
        item_count >= min_items and
        news_count >= min_news and
        market_data_count >= min_market_data
    )
    
    log_compliance_event(
        event_type="SUFFICIENCY_CHECK",
        target=pack.target,
        details={
            "score": score,
            "is_sufficient": is_sufficient,
            "item_count": item_count,
            "news_count": news_count,
            "market_data_count": market_data_count,
            "has_stale": has_stale,
        },
        status="PASSED" if is_sufficient else "WARNING",
    )
    
    return SufficiencyResult(
        score=score,
        item_count=item_count,
        news_count=news_count,
        market_data_count=market_data_count,
        computed_metric_count=computed_count,
        has_stale_items=has_stale,
        is_sufficient=is_sufficient,
    )


# ── 4. Scenario EV & Price Shock Helpers ─────────────────────────────────────



