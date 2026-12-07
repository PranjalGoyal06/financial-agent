from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SCALE Finance Agent"
    api_prefix: str = ""
    default_user_id: str = "local-user"
    database_url: str = Field(
        default="postgresql+asyncpg://scale:scale_dev_password@127.0.0.1:5432/scale_finance",
        validation_alias="DATABASE_URL",
    )
    # ── LLM provider selection ─────────────────────────────────────────────────
    llm_provider: str = Field(default="groq", validation_alias="LLM_PROVIDER")
    # ── Groq ───────────────────────────────────────────────────────────────────
    groq_api_key: str | None = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str | None = Field(default=None, validation_alias="GROQ_MODEL")
    # ── Gemini ─────────────────────────────────────────────────────────────────
    gemini_api_key: str | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_model: str | None = Field(default="gemini-3.5-flash-lite", validation_alias="GEMINI_MODEL")
    # ── Ollama ─────────────────────────────────────────────────────────────────
    ollama_base_url: str = Field(
        default="http://localhost:11434", validation_alias="OLLAMA_BASE_URL"
    )
    ollama_model: str = Field(default="gemma4:e4b", validation_alias="OLLAMA_MODEL")
    # ── Ollama Cloud ───────────────────────────────────────────────────────────
    ollama_cloud_base_url: str | None = Field(default=None, validation_alias="OLLAMA_CLOUD_BASE_URL")
    ollama_cloud_model: str | None = Field(default="nemotron-3-super:cloud", validation_alias="OLLAMA_CLOUD_MODEL")
    ollama_cloud_api_key: str | None = Field(default=None, validation_alias="OLLAMA_CLOUD_API_KEY")
    # ── Model routing ──────────────────────────────────────────────────────────
    # Each role maps to "provider[:model]" entries, comma-separated; entries after
    # the first are fallbacks tried in order. A bare provider uses that provider's
    # default model. Override per role with e.g. LLM_ROUTE_RESEARCH_ANALYSIS.
    llm_route_chat: str = Field(default="", validation_alias="LLM_ROUTE_CHAT")
    llm_route_commands: str = Field(default="groq,gemini", validation_alias="LLM_ROUTE_COMMANDS")
    llm_route_research_light: str = Field(default="groq,gemini", validation_alias="LLM_ROUTE_RESEARCH_LIGHT")
    llm_route_research_analysis: str = Field(default="groq,gemini", validation_alias="LLM_ROUTE_RESEARCH_ANALYSIS")
    llm_route_research_cio: str = Field(default="gemini,groq", validation_alias="LLM_ROUTE_RESEARCH_CIO")
    # Extra models offered in the chat model picker, per provider, comma-separated.
    # Each provider's default model (GROQ_MODEL, GEMINI_MODEL, ...) is always offered.
    llm_models_groq: str = Field(default="", validation_alias="LLM_MODELS_GROQ")
    llm_models_gemini: str = Field(default="gemini-3.6-flash", validation_alias="LLM_MODELS_GEMINI")
    llm_models_ollama: str = Field(default="", validation_alias="LLM_MODELS_OLLAMA")
    llm_models_ollama_cloud: str = Field(default="gemma4:31b-cloud", validation_alias="LLM_MODELS_OLLAMA_CLOUD")
    # Minimum spacing between Gemini calls inside a research run (free-tier quota).
    # Chat is never paced. 0 disables pacing.
    gemini_research_min_interval_s: float = Field(default=6.0, validation_alias="GEMINI_RESEARCH_MIN_INTERVAL_S")
    # Run scheduled research inside the web process (single-process dev). Default:
    # the separate worker (`python -m app.worker`) runs schedules.
    scheduler_in_web: bool = Field(default=False, validation_alias="SCHEDULER_IN_WEB")
    # File the worker touches every 30s while its scheduler is alive, for container
    # healthchecks. Empty disables it.
    worker_heartbeat_file: str = Field(default="", validation_alias="WORKER_HEARTBEAT_FILE")
    # Per-run research budget: LLM calls and wall-clock minutes.
    research_max_llm_calls: int = Field(default=150, validation_alias="RESEARCH_MAX_LLM_CALLS")
    research_max_minutes: float = Field(default=45.0, validation_alias="RESEARCH_MAX_MINUTES")
    # Parallel per-ticker pipelines in a research run.
    research_ticker_concurrency: int = Field(default=2, validation_alias="RESEARCH_TICKER_CONCURRENCY")
    # ── Tavily ─────────────────────────────────────────────────────────────────
    tavily_api_key: str | None = Field(default=None, validation_alias="TAVILY_API_KEY")
    # ── ChromaDB ───────────────────────────────────────────────────────────────
    chroma_host: str = Field(default="localhost", validation_alias="CHROMA_HOST")
    chroma_port: int = Field(default=8001, validation_alias="CHROMA_PORT")
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    model_config = SettingsConfigDict(
        env_prefix="SCALE_",
        env_file=(
            str(Path(__file__).resolve().parent.parent.parent / ".env"),
            str(Path(__file__).resolve().parent.parent / ".env"),
            ".env",
            "backend/.env"
        ),
        extra="ignore",
    )


settings = Settings()
