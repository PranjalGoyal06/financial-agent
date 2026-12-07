"""Request and response models for the artifacts endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ArtifactCreate(BaseModel):
    title: str
    content_markdown: str
    tags: list[str] = []
    metadata_json: dict[str, Any] = {}
    source_type: str = "user_upload"


class ArtifactUpdate(BaseModel):
    title: str | None = None


class ArtifactResponse(BaseModel):
    id: str
    title: str
    source_type: str
    source_ref_id: str | None
    content_markdown: str
    tags: list[str]
    metadata_json: dict[str, Any] | None
    created_at: str | None


class ArtifactList(BaseModel):
    artifacts: list[ArtifactResponse]


class ArtifactWriteResult(BaseModel):
    id: str
    title: str
    status: str
