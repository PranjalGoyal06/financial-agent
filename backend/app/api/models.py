"""The model catalog the frontend's picker reads, built from settings."""

from __future__ import annotations

from typing import get_args

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings
from app.llm.provider import (
    SUPPORTED_PROVIDERS,
    Role,
    is_provider_configured,
    provider_models,
    route_for,
)

router = APIRouter(tags=["models"])

_LABELS = {"groq": "Groq", "gemini": "Google Gemini", "ollama": "Ollama (local)", "ollama_cloud": "Ollama Cloud"}


class ProviderModels(BaseModel):
    id: str
    label: str
    configured: bool
    local: bool
    models: list[str]


class ModelCatalog(BaseModel):
    default_provider: str
    providers: list[ProviderModels]
    routes: dict[str, list[str]]


@router.get("/models", response_model=ModelCatalog)
async def list_models() -> ModelCatalog:
    providers = [
        ProviderModels(
            id=p,
            label=_LABELS.get(p, p),
            configured=is_provider_configured(p),
            local=p == "ollama",
            models=provider_models(p),
        )
        for p in SUPPORTED_PROVIDERS
    ]
    routes = {
        role: [f"{s.provider}:{s.model}" if s.model else s.provider for s in route_for(role)]
        for role in get_args(Role)
    }
    return ModelCatalog(default_provider=settings.llm_provider.lower(), providers=providers, routes=routes)
