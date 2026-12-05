from __future__ import annotations

from app import prompts
from app.evidence.schemas import EvidencePack
from app.research.prompts import format_evidence_pack

SYSTEM_PROMPT = prompts.load("research/macro_system")

USER_TEMPLATE = prompts.load("research/macro_user")


def get_macro_messages(pack: EvidencePack) -> list[dict[str, str]]:
    """Return the system and user messages for the Macro Synthesis node."""
    formatted_evidence = format_evidence_pack(pack)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": USER_TEMPLATE.format(formatted_evidence=formatted_evidence),
        },
    ]
