"""Response models for the research endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

RunStatus = Literal["running", "completed", "failed", "cancelled"]
Number = int | float


class RunStarted(BaseModel):
    run_id: str
    status: str


class CancelResult(BaseModel):
    status: Literal["cancelled", "not_running"]
    message: str


class StatusResult(BaseModel):
    status: str


class RunStatusResponse(BaseModel):
    run_id: str
    status: RunStatus
    failed_sections: int
    errors: list[str]


class RunEvent(BaseModel):
    timestamp: str
    node: str
    target: str | None
    event_type: str
    level: str
    summary: str
    payload: dict[str, Any]


class RunEvents(BaseModel):
    run_id: str
    events: list[RunEvent]


class ResearchRun(BaseModel):
    id: str
    title: str | None
    status: RunStatus
    started_at: str
    completed_at: str | None


class ResearchRunList(BaseModel):
    runs: list[ResearchRun]


class ScheduleCreated(BaseModel):
    id: str
    cron_expression: str
    watchlist_id: str | None
    is_active: bool
    created_at: str | None


class ResearchSchedule(BaseModel):
    id: str
    cron_expression: str
    watchlist_id: str | None
    watchlist_name: str | None
    is_active: bool
    next_run_time: str | None
    created_at: str | None


class ResearchScheduleList(BaseModel):
    schedules: list[ResearchSchedule]


class TickerRecommendation(BaseModel):
    ticker: str
    recommendation: str | None
    confidence_score: Number | None
    last_updated: datetime
    run_id: str | None


class TickerRecommendationList(BaseModel):
    recommendations: list[TickerRecommendation]


class ResearchArtifact(BaseModel):
    run_id: str | None
    artifact_type: str | None
    target: str | None
    content_markdown: str
    evidence_pack: list[Any]
    recommendation: str | None
    confidence_score: Number | None
    created_at: str
