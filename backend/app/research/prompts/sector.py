from __future__ import annotations

from app import prompts
from app.evidence.schemas import EvidencePack
from app.research.prompts import format_evidence_pack

SYSTEM_PROMPT = prompts.load("research/sector_system")

USER_TEMPLATE = prompts.load("research/sector_user")


def get_sector_messages(sector_name: str, pack: EvidencePack) -> list[dict[str, str]]:
    """Return the system and user messages for the Sector Synthesis node."""
    formatted_evidence = format_evidence_pack(pack)
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(sector_name=sector_name)},
        {
            "role": "user",
            "content": USER_TEMPLATE.format(
                sector_name=sector_name, formatted_evidence=formatted_evidence
            ),
        },
    ]
