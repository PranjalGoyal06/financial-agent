"""Blocking citation enforcement for research syntheses.

A synthesis may only cite evidence ids that exist in its pack. When it cites
unknown ids, the model gets one repair attempt with the bad ids and the valid
ids listed. If the repair still cites unknown ids, the caller is told to
discard or downgrade the section instead of publishing fabricated citations.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TypeVar

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

from app.evidence.lib import validate_citations
from app.evidence.schemas import EvidencePack
from app.llm.provider import Role, structured_for_role

logger = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)

_REPAIR_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "You fix citations in a research note. Citations look like [evidence_id]. "
        "Remove or replace every citation whose id is not in the list of valid ids. "
        "Do not change any recommendation, score or number, and do not add claims. "
        "Return the same JSON object with only the citation text fixed.",
    ),
    ("user", "Invalid ids: {invalid}\n\nValid ids: {valid}\n\nNote JSON:\n{note}"),
])


async def enforce_citations(
    result: M,
    pack: EvidencePack,
    cited_text: Callable[[M], str],
    role: Role = "research_analysis",
) -> tuple[M, list[str]]:
    """Return ``(result, still_invalid_ids)`` after at most one repair attempt.

    An empty list means every citation in the returned result resolves.
    """
    check = validate_citations(cited_text(result), pack)
    if check.is_valid:
        return result, []

    logger.warning("Invalid citations for %s: %s; attempting one repair.", pack.target, check.invalid_citations)
    try:
        model = structured_for_role(type(result), role, temperature=0.0)
        repaired = await (_REPAIR_PROMPT | model).ainvoke({
            "invalid": ", ".join(check.invalid_citations),
            "valid": ", ".join(sorted(pack.item_ids)),
            "note": result.model_dump_json(),
        })
    except Exception as exc:  # repair is best-effort; the caller handles the failure
        logger.warning("Citation repair failed for %s: %s", pack.target, exc)
        return result, check.invalid_citations

    if repaired is None:
        return result, check.invalid_citations
    recheck = validate_citations(cited_text(repaired), pack)
    return repaired, recheck.invalid_citations
