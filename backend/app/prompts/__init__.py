"""Prompt text lives in Markdown files next to this module.

``load("chat/system")`` returns the text of ``chat/system.md``. Files use
``{name}`` placeholders, filled by ``str.format`` or by a ChatPromptTemplate,
so a literal brace in a prompt is written ``{{`` or ``}}``.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

_DIR = Path(__file__).parent


@cache
def load(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def render(name: str, **values: object) -> str:
    return load(name).format(**values)
