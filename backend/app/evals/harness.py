"""Offline eval harness over cached research output (Phase 5b).

Reads stored research artifacts (each carries its evidence pack), so no LLM
or network call is made. Three metrics:

- citation precision: share of cited ids that resolve to an item in that
  artifact's own evidence pack. Grouped citations such as ``[a, b]`` count
  as two ids.
- schema validity: share of artifacts whose evidence pack parses and, for
  ticker artifacts, whose verdict and confidence are in range.
- run-to-run agreement: for tickers researched in more than one run, how
  often consecutive verdicts match exactly, and how often they point the
  same way (positive, neutral or negative).

Usage: ``uv run python -m app.evals.harness [--runs N] [--json]``
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select

from app.evidence.schemas import EvidencePack

# One bracket group, either [..] or 【..】, holding one or more comma-separated ids.
_GROUP = re.compile(r"[\[【]([A-Za-z0-9_\-]+(?:\s*,\s*[A-Za-z0-9_\-]+)*)[\]】]")
_VERDICTS = {"buy", "add", "hold", "reduce", "sell", "strong_sell", "watch", "no_action", "insufficient_data"}
_DIRECTION = {
    "buy": "positive", "add": "positive",
    "hold": "neutral", "watch": "neutral", "no_action": "neutral",
    "reduce": "negative", "sell": "negative", "strong_sell": "negative",
}


def extract_citations(text: str) -> list[str]:
    ids: list[str] = []
    for group in _GROUP.findall(text or ""):
        ids.extend(part.strip() for part in group.split(","))
    return ids


@dataclass
class ArtifactScore:
    run_id: str | None
    artifact_type: str
    target: str | None
    cited: int = 0
    resolved: int = 0
    unresolved_ids: list[str] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)


def score_artifact(content: str, meta: dict[str, Any], run_id: str | None) -> ArtifactScore:
    kind = meta.get("artifact_type") or "unknown"
    score = ArtifactScore(run_id=run_id, artifact_type=kind, target=meta.get("target"))

    pack: EvidencePack | None = None
    raw = meta.get("evidence_pack_json")
    if not raw:
        score.schema_errors.append("missing evidence pack")
    else:
        try:
            pack = EvidencePack.model_validate_json(raw) if isinstance(raw, str) else EvidencePack.model_validate(raw)
        except ValidationError as exc:
            score.schema_errors.append(f"evidence pack invalid: {exc.error_count()} errors")

    if kind == "ticker":
        if meta.get("recommendation") not in _VERDICTS:
            score.schema_errors.append(f"bad recommendation: {meta.get('recommendation')!r}")
        conf = meta.get("confidence_score")
        if not isinstance(conf, (int, float)) or not 0 <= conf <= 100:
            score.schema_errors.append(f"bad confidence: {conf!r}")

    ids = extract_citations(content)
    score.cited = len(ids)
    if pack is not None:
        valid = pack.item_ids
        score.resolved = sum(1 for i in ids if i in valid)
        score.unresolved_ids = sorted({i for i in ids if i not in valid})
    return score


def agreement(history: dict[str, list[str]]) -> dict[str, Any]:
    """history maps ticker -> verdicts in chronological order."""
    pairs = exact = same_direction = 0
    flips: dict[str, list[str]] = {}
    for ticker, verdicts in history.items():
        for a, b in zip(verdicts, verdicts[1:]):
            pairs += 1
            exact += a == b
            da, db = _DIRECTION.get(a), _DIRECTION.get(b)
            same_direction += da is not None and da == db
            if a != b:
                flips.setdefault(ticker, []).append(f"{a}->{b}")
    return {
        "pairs": pairs,
        "exact": exact / pairs if pairs else None,
        "same_direction": same_direction / pairs if pairs else None,
        "changes": flips,
    }


def summarise(scores: list[ArtifactScore], history: dict[str, list[str]]) -> dict[str, Any]:
    cited = sum(s.cited for s in scores)
    resolved = sum(s.resolved for s in scores)
    by_type: dict[str, dict[str, int]] = defaultdict(lambda: {"artifacts": 0, "cited": 0, "resolved": 0, "schema_ok": 0})
    for s in scores:
        row = by_type[s.artifact_type]
        row["artifacts"] += 1
        row["cited"] += s.cited
        row["resolved"] += s.resolved
        row["schema_ok"] += not s.schema_errors
    return {
        "artifacts": len(scores),
        "citation_precision": resolved / cited if cited else None,
        "schema_validity": sum(not s.schema_errors for s in scores) / len(scores) if scores else None,
        "by_type": dict(by_type),
        "agreement": agreement(history),
        "problems": [asdict(s) for s in scores if s.schema_errors or s.unresolved_ids],
    }


async def evaluate(last_runs: int | None = None) -> dict[str, Any]:
    from app.db import AsyncSessionLocal
    from app.models import Artifact

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(Artifact).where(Artifact.source_type == "research").order_by(Artifact.created_at)
        )).scalars().all()

    if last_runs:
        run_order = list(dict.fromkeys(a.source_ref_id for a in rows))
        keep = set(run_order[-last_runs:])
        rows = [a for a in rows if a.source_ref_id in keep]

    scores = [score_artifact(a.content_markdown, a.meta, a.source_ref_id) for a in rows]
    history: dict[str, list[str]] = defaultdict(list)
    for a in rows:
        meta = a.meta
        if meta.get("artifact_type") == "ticker" and meta.get("recommendation"):
            history[meta.get("target") or a.ticker].append(meta["recommendation"])
    return summarise(scores, dict(history))


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _print(report: dict[str, Any]) -> None:
    print(f"Artifacts scored: {report['artifacts']}")
    print(f"Citation precision: {_pct(report['citation_precision'])}")
    print(f"Schema validity: {_pct(report['schema_validity'])}")
    for kind, row in sorted(report["by_type"].items()):
        prec = row["resolved"] / row["cited"] if row["cited"] else None
        print(f"  {kind:<10} n={row['artifacts']:<3} citations {_pct(prec)} of {row['cited']}, schema ok {row['schema_ok']}")
    agr = report["agreement"]
    print(f"Run-to-run agreement over {agr['pairs']} consecutive pairs: "
          f"exact {_pct(agr['exact'])}, same direction {_pct(agr['same_direction'])}")
    for ticker, changes in agr["changes"].items():
        print(f"  {ticker}: {', '.join(changes)}")
    for p in report["problems"][:15]:
        issues = p["schema_errors"] + ([f"unresolved {p['unresolved_ids']}"] if p["unresolved_ids"] else [])
        print(f"  ! {p['artifact_type']} {p['target'] or ''} ({p['run_id']}): {'; '.join(issues)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--runs", type=int, help="only the last N research runs")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.runs))
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        _print(report)


if __name__ == "__main__":
    main()
