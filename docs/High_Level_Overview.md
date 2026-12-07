# High Level Overview — SCALE Finance Agent

> **PAISA** — Portfolio Advisor and Investment Strategist Agent.
> A portfolio-aware investment intelligence system with a React chat UI, a
> FastAPI backend, a LangGraph ReAct agent, and a multi-stage deep research
> pipeline.

This document describes the tree on `main`. Work happens in sibling git
worktrees under `~/Projects/financial-agent/`, one per branch cut from
`origin/main`. The `main/` worktree is a reference checkout and is not edited
during normal development; the local `dev/` worktree is never pulled into.
Paths below are relative to the repository root.

---

## 1. Repository Layout

```
.
├── backend/
│   ├── app/                    # FastAPI application package, one package per feature
│   │   ├── main.py             # App factory: lifespan (migrations, optional scheduler), CORS, /api/v1 mount
│   │   ├── api/                # api_router assembly + /health and /models routes
│   │   ├── config.py           # Pydantic Settings (env vars, model routes, research budget)
│   │   ├── db.py               # Async SQLAlchemy engine, session factory, init_db (Alembic upgrade)
│   │   ├── models.py           # ORM models (User, Portfolio, Holdings, Artifacts, Research*, Chat*, …)
│   │   ├── schemas.py          # Chat, health and model-catalog request/response models
│   │   ├── checkpointer.py     # AsyncPostgresSaver context for resumable research runs
│   │   ├── worker.py           # Background worker: runs scheduled research (python -m app.worker)
│   │   ├── cli.py              # One-off research runs, resume, list schedules (python -m app.cli)
│   │   ├── portfolio_parser.py # Tradebook CSV parser (header aliases, exchange suffixes)
│   │   ├── chat/               # Chat router, SSE service, ReAct agent, tools, slash-command registry
│   │   ├── compare/            # /compare command graph
│   │   ├── create_artifact/    # /create-artifact command graph
│   │   ├── recommend/          # /recommend command graph
│   │   ├── portfolio/          # Router, service, repository, FIFO lot matching, schemas, agent tool
│   │   ├── watchlist/          # Router, service, schemas, agent tools
│   │   ├── artifacts/          # Library (artifacts) router and schemas
│   │   ├── research/           # Deep research graph, nodes, router, scheduler, budget, store, track record
│   │   ├── briefing/           # Morning briefing router, service, schemas
│   │   ├── market_data/        # MarketDataService (cache + rate limit), yfinance provider, router, tools
│   │   ├── instruments/        # Instrument table: symbol identity, resolution, profiles
│   │   ├── search/             # Tavily client + tool, stock autocomplete router
│   │   ├── quant/              # Quantitative metrics + compute_metrics_tool
│   │   ├── ta/                 # Technical analysis (SMA, EMA, RSI)
│   │   ├── evidence/           # Evidence schemas, citation validation, sufficiency score
│   │   ├── llm/                # Provider factory and role-based model routing
│   │   ├── prompts/            # Prompt text as Markdown (chat, commands, create_artifact, research)
│   │   └── evals/              # Offline eval harness over stored research output
│   ├── migrations/             # Alembic migrations
│   ├── scripts/                # Maintenance scripts (seed instruments, stats, …)
│   └── tests/                  # pytest suite (unit/, market_data/, endpoint tests)
├── frontend/
│   ├── src/
│   │   ├── main.tsx            # React entry point (Mantine, React Query, router)
│   │   ├── router.tsx          # Route table, lazy-loaded pages
│   │   ├── theme.ts            # Mantine theme
│   │   ├── api/                # Generated schema.d.ts, openapi-fetch client, React Query hooks, type aliases
│   │   ├── components/         # AppLayout shell and shared UI (StockSearch, Sparkline, Stance, …)
│   │   ├── features/           # home, chat, portfolio, research, library, settings
│   │   └── lib/                # Pure helpers (SSE parsing, research event folding, formatting)
│   ├── openapi.json            # Backend OpenAPI snapshot the client is generated from
│   ├── vite.config.ts          # Dev server + API proxy
│   └── package.json
├── docs/                       # Project documentation (finished plans live in docs/archive/)
├── sample_imports/             # Sample CSV tradebooks for testing
├── docker-compose.yml          # Postgres + ChromaDB containers
├── alembic.ini                 # Alembic configuration
├── pyproject.toml              # Python project metadata + dependencies (uv)
└── .env.example                # Template for local environment variables
```

---

## 2. Infrastructure & Configuration

### 2.1 Docker Compose Services

| Service      | Image                    | Port        | Purpose                       |
| ------------ | ------------------------ | ----------- | ----------------------------- |
| **postgres** | `postgres:16-alpine`     | `5432:5432` | Primary data store            |
| **chroma**   | `chromadb/chroma:0.5.23` | `8001:8000` | Vector store for research RAG |

### 2.2 Environment Variables ([config.py](../backend/app/config.py))

| Variable                     | Default                                   | Purpose                                                  |
| ---------------------------- | ----------------------------------------- | -------------------------------------------------------- |
| `DATABASE_URL`               | `postgresql+asyncpg://…@127.0.0.1:5432/scale_finance` | Async Postgres connection                    |
| `LLM_PROVIDER`               | `groq`                                    | Default chat provider: `groq`, `gemini`, `ollama`, `ollama_cloud` |
| `GROQ_API_KEY` / `GROQ_MODEL`| —                                         | Groq key and model override                              |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | — / `gemini-3.5-flash-lite`          | Google Gemini key and default model                      |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / `gemma4:e4b` | Local Ollama                                       |
| `OLLAMA_CLOUD_BASE_URL` / `OLLAMA_CLOUD_MODEL` / `OLLAMA_CLOUD_API_KEY` | — | Remote Ollama Cloud                              |
| `LLM_ROUTE_CHAT`, `LLM_ROUTE_TITLE`, `LLM_ROUTE_COMMANDS`, `LLM_ROUTE_RESEARCH_LIGHT`, `LLM_ROUTE_RESEARCH_ANALYSIS`, `LLM_ROUTE_RESEARCH_CIO` | e.g. `groq,gemini` | Ordered provider[:model] fallbacks per role (`TITLE` empty = the chat route) |
| `LLM_MODELS_<PROVIDER>`      | —                                         | Extra models offered in the Settings model picker        |
| `GEMINI_RESEARCH_MIN_INTERVAL_S` | `6.0`                                 | Pacing between Gemini calls inside a research run        |
| `SCHEDULER_IN_WEB`           | `false`                                   | Run the schedule poller inside uvicorn instead of the worker |
| `RESEARCH_MAX_LLM_CALLS` / `RESEARCH_MAX_MINUTES` | `150` / `45`         | Per-run budget                                           |
| `RESEARCH_TICKER_CONCURRENCY`| `2`                                       | Tickers researched in parallel                           |
| `TAVILY_API_KEY`             | —                                         | Tavily web search API key                                |
| `CHROMA_HOST` / `CHROMA_PORT`| `localhost` / `8001`                      | ChromaDB                                                 |
| `cors_origins`               | `localhost:5173`, `127.0.0.1:5173`        | Allowed CORS origins                                     |

---

## 3. Backend Architecture

### 3.1 FastAPI Application ([main.py](../backend/app/main.py))

**Lifespan:** On startup `init_db()` runs `alembic upgrade head` and sets up the
LangGraph checkpointer tables. If `SCHEDULER_IN_WEB=true` it also starts the
research scheduler; otherwise scheduled runs belong to the worker.

**Routing:** Each feature package owns its `router.py` (router → service →
repository). [api/\_\_init\_\_.py](../backend/app/api/__init__.py) assembles them
into one `api_router`, mounted at **`/api/v1`**. Every JSON endpoint declares a
Pydantic `response_model`, so the OpenAPI schema describes every response and
the frontend client is generated from it (§7.5).

**API Endpoints** (all under `/api/v1`):

| Method   | Path                                   | Purpose                                                |
| -------- | -------------------------------------- | ------------------------------------------------------ |
| `GET`    | `/health`                              | Health check + runtime info                            |
| `GET`    | `/models`                              | Configured providers and models for the model picker   |
| `POST`   | `/chat`                                | SSE-streamed chat turn (agent or slash command)        |
| `GET/POST` | `/chat/sessions`                     | List / create chat sessions                            |
| `GET/PATCH/DELETE` | `/chat/sessions/{id}`        | Load messages / rename / delete a session              |
| `GET`    | `/portfolio`                           | Holdings for the user                                  |
| `GET`    | `/portfolio/quotes`                    | Quotes + one-month sparklines for held tickers         |
| `GET`    | `/portfolio/valued`                    | Holdings with market value, P&L and latest verdicts    |
| `POST`   | `/portfolio/upload`                    | Tradebook CSV → FIFO lot matching → replace holdings   |
| `GET/POST` | `/watchlists`                        | List / create watchlists                               |
| `PATCH/DELETE` | `/watchlists/{id}`               | Rename / delete a custom watchlist                     |
| `GET/POST` | `/watchlists/{id}/items`             | List / add tickers                                     |
| `DELETE` | `/watchlists/{id}/items/{ticker}`      | Remove a ticker                                        |
| `GET/POST` | `/artifacts`                         | Library: list / save artifacts                         |
| `PATCH/DELETE` | `/artifacts/{id}`                | Rename / delete an artifact                            |
| `GET`    | `/briefing/`                           | Morning briefing                                       |
| `GET`    | `/tools/resolve-asset`, `/tools/quote`, `/tools/historical-data` | Market data *(market_data)*  |
| `GET`    | `/search/stocks`                       | Stock autocomplete from the instruments table          |
| *various* | `/research/…`                         | Research runs, events, schedules, reports (§5.4)       |

**SSE Chat Protocol** (`POST /api/v1/chat`):
The chat endpoint returns a `text/event-stream` with these event types:
- `run_start` — turn begun (carries `thread_id`)
- `token` — incremental LLM token
- `tool_call` — tool invocation with name + args
- `tool_result` — tool output (status + summary)
- `error` — error during processing
- `final` — stream complete

The service watches `raw_request.is_disconnected()`. If the client aborts the
stream (stop button or a new prompt), the backend stops graph iteration and
token generation, and the partial reply is still saved to the session.

### 3.2 Database Layer

**Engine & Sessions** ([db.py](../backend/app/db.py)):
- Async SQLAlchemy engine with `NullPool` and `pool_pre_ping`.
- `AsyncSessionLocal` factory; `get_session()` FastAPI dependency.
- Schema changes go through Alembic ([migrations/](../backend/migrations/)); `init_db()` upgrades to head.

**ORM Models** ([models.py](../backend/app/models.py)):

| Model                  | Table                | Key Columns                                                                 |
| ---------------------- | -------------------- | --------------------------------------------------------------------------- |
| **UserModel**          | `users`              | `id` (str PK), `created_at`                                                |
| **PortfolioModel**     | `portfolios`         | `user_id` FK, `name`, `realized_pnl`, timestamps                           |
| **PortfolioImportModel** | `portfolio_imports` | `portfolio_id` FK, `source_filename`, `status`, `imported_count`, `rejected_count` |
| **HoldingModel**       | `holdings`           | `portfolio_id`/`import_id` FKs, `raw_ticker`, `canonical_ticker`, `exchange`, `asset_class`, `quantity`, `avg_cost`, `currency`, `purchase_date` |
| **MarketSnapshotModel** | `market_snapshots`  | `ticker`, `snapshot_type`, `params_hash` (unique), `payload_json`, `provider`, `fresh_until` |
| **InstrumentModel**    | `instruments`        | `ticker` PK, `name`, `exchange`, `sector`, `industry`, `asset_class`, `aliases` |
| **WatchlistModel**     | `watchlists`         | `user_id` FK, `name`, `slug`, `type` (`portfolio`, `custom`), timestamps   |
| **WatchlistItem**      | `watchlist_items`    | `watchlist_id` FK, `canonical_ticker`, `exchange`                          |
| **Artifact**           | `artifacts`          | `source_type`, `source_ref_id` (run id for research), `title`, `content_markdown`, `tags`, `metadata_json` (artifact type, target, verdict, evidence pack), `ticker`, `chroma_indexed` |
| **AuditEventModel**    | `audit_events`       | `request_id`, `command`, `model_provider`, `model_name`, `payload_json`, `evidence_ids` |
| **ResearchRunModel**   | `research_runs`      | `user_id`, `watchlist_id` FK, `title`, `status` (`running`, `completed`, `failed`, `cancelled`), `started_at`, `completed_at`, `errors` |
| **ResearchRunEventModel** | `research_run_events` | `run_id` FK, `node`, `target`, `event_type`, `level`, `summary`, `payload_json`, `created_at` |
| **RecommendationLogModel** | `recommendation_log` | `run_id`, `ticker`, `recommendation`, `confidence_score`, `target_price`, `price_at_recommendation`, `recommended_on` |
| **ResearchScheduleModel** | `research_schedules` | `user_id`, `cron_expression`, `watchlist_id` FK, `is_active`, `next_run_at` |
| **ChatSessionModel**   | `chat_sessions`      | `user_id`, `title`, `title_source` (`default`, `auto`, `user`), `pinned`, `archived`, timestamps (`updated_at` = last turn) |
| **ChatMessageModel**   | `chat_messages`      | `session_id` FK, `role`, `content`, `thinking`, `blocks_json`, `tool_calls` |

---

## 4. LangGraph Chat Agent ([chat/](../backend/app/chat/))

A chat turn is handled by [chat/service.py](../backend/app/chat/service.py), which routes the message, runs a graph, streams SSE events and persists the turn.

### Architecture & Routing
[chat/commands.py](../backend/app/chat/commands.py) is the one place a message is routed to a command graph. `match_command()` checks the message against the `COMMANDS` registry:
- `/compare` → [compare/graph.py](../backend/app/compare/graph.py)
- `/create-artifact` → [create_artifact/graph.py](../backend/app/create_artifact/graph.py)
- `/recommend` → [recommend/graph.py](../backend/app/recommend/graph.py)

Anything else goes to the free-form `paisa_agent` built in [chat/agent.py](../backend/app/chat/agent.py) (`create_react_agent` with a `SequentialToolNode`). Command graphs emit their result as a card envelope that the frontend renders. `/research` is handled in the frontend: it calls `POST /research/trigger` for the mentioned watchlist (or the portfolio) and links to the run.

### Session Management
[chat/router.py](../backend/app/chat/router.py) lists sessions (pinned first, then by last activity) with `q` (ILIKE over titles and message text) and `archived` filters; `PATCH /chat/sessions/{id}` partially updates `title`, `pinned` and `archived`. After the first reply, [chat/titles.py](../backend/app/chat/titles.py) titles the session with one call on the `title` role ([prompts/chat/title.md](../backend/app/prompts/chat/title.md)), falling back to the message's first six words, and pushes it as a `session_title` SSE event. A renamed session has `title_source = "user"` and is never retitled.

### Context Management
`chat_messages` is the only conversation store. Each turn loads the session's recent user and assistant messages from it, so free-form chat and slash commands share one memory and the session view shows exactly what the agent saw. The agent trims history to `HISTORY_TOKEN_BUDGET` (8000 tokens) with `trim_messages` before each model call. No chat checkpointer is used.

### System Prompt
The system prompt lives in [prompts/chat/system.md](../backend/app/prompts/chat/system.md) and is rendered per request with `{portfolio_context}` — the user's current holdings as a markdown table. The agent persona is **PAISA** (Portfolio Advisor and Investment Strategist Agent). When the request carries `lenses` (`fundamentals`, `technicals`, `valuation`, `risk`, `news`), [prompts/chat/lenses.md](../backend/app/prompts/chat/lenses.md) and one line per lens from [prompts/chat/lens/](../backend/app/prompts/chat/lens/) are appended. Lenses change focus only; the tools are the same.

### Agent Tools ([chat/tools.py](../backend/app/chat/tools.py))

| Category        | Tool                              | Source Module       |
| --------------- | --------------------------------- | ------------------- |
| **Market Data** | `resolve_asset_tool`              | `market_data/tools` |
|                 | `get_quote_tool`                  | `market_data/tools` |
|                 | `get_historical_data_tool`        | `market_data/tools` |
|                 | `get_fundamentals_tool`           | `market_data/tools` |
|                 | `get_instrument_metadata_tool`    | `market_data/tools` |
| **Search**      | `web_search_tool`                 | `search/tools`      |
| **Quant + TA**  | `compute_metrics_tool` (returns, volatility, drawdown, Sharpe, 52w distance, SMA/EMA/RSI) | `quant/tools` |
| **Research**    | `get_ticker_recommendation_tool`  | `portfolio/tools`   |
| **Watchlists**  | `list_watchlists_tool`            | `watchlist/tools`   |
|                 | `get_watchlist_items_tool`        | `watchlist/tools`   |

### Execution Flow

```
User message → chat/commands.match_command
                  ├── slash command → command graph → card + text
                  └── free-form     → LLM Agent Node
                                         ├── (has tool_calls) → SequentialToolNode → back to LLM
                                         └── (no tool_calls)  → END (final response)
```

The LLM decides autonomously which tools to invoke and may loop through
multiple tool-call rounds before producing a final response.

---

## 5. Deep Research Pipeline ([research/](../backend/app/research/))

A LangGraph `StateGraph` that produces structured investment research reports
with evidence-backed citations. Runs are checkpointed in Postgres, so a failed
or cancelled run can resume without redoing finished steps.

### 5.1 State Schema ([state.py](../backend/app/research/state.py))

**`ResearchState(TypedDict)`** tracks:
- **Targets:** `tickers`, `discovered_tickers`, `sectors`, `ticker_to_sector` mapping
- **Evidence packs:** `macro_evidence`, `sector_evidence` (dict), `ticker_evidence` (dict), `portfolio_evidence`
- **Synthesis outputs:** `macro_synthesis`, `sector_synthesis` (dict), `ticker_synthesis` (dict), `portfolio_synthesis`
- **Metadata:** `run_id`, `user_id`, `watchlist_id`, `errors`
- **Orchestration Configuration:** `async_execution` (bool)

Concurrent updates from the per-ticker branches merge through
`Annotated[dict, merge_dict]` and `Annotated[list, append_list]` reducers.

### 5.2 Pipeline Graph ([graph.py](../backend/app/research/graph.py))

```
START → plan_macro_sector → collect_macro_sector → macro_synthesis
      → sector_synthesis → discover_screen → plan_tickers
      → research_ticker × N   (one Send per ticker, run in parallel)
      → reconcile_with_prior → portfolio_synthesis → persist → END
```

Macro and sector synthesis run before discovery, because spillover extraction
reads their text. `fan_out_tickers` sends one `research_ticker` task per ticker;
`RESEARCH_TICKER_CONCURRENCY` caps how many run at once. Inside a node,
`run_concurrently` ([utils.py](../backend/app/research/utils.py)) falls back to
sequential execution when `async_execution` is off (e.g. for local models).

A per-run **budget** ([budget.py](../backend/app/research/budget.py)) caps LLM
calls and wall-clock minutes through a callback on the graph config. Once spent,
further calls fail, the node records a failed section, and the fan-out skips
tickers it has not started.

### 5.3 Node Details ([nodes/](../backend/app/research/nodes/))

| Node                     | File                | What It Does                                                                                  |
| ------------------------ | ------------------- | --------------------------------------------------------------------------------------------- |
| **plan_macro_sector**    | `planner.py`        | Resolves the watchlist → initial tickers and sectors. Caches instrument metadata. |
| **collect_macro_sector** | `collection.py`     | Gathers Tavily macro/sector news using LLM-generated search queries. |
| **macro_synthesis**      | `synthesis.py`      | LLM structured output → `MacroSynthesis`. Citation validation against the evidence pack. |
| **sector_synthesis**     | `synthesis.py`      | One LLM call per sector → `SectorSynthesis`. Citation validation. |
| **discover_screen**      | `discovery.py`      | Finds off-watchlist candidates via Nifty 500 price screening and macro/sector spillover extraction. Grades candidates. |
| **plan_tickers**         | `planner.py`        | Merges watchlist and discovered tickers into the final list and maps sectors. |
| **research_ticker**      | `ticker.py`         | Per-ticker pipeline: collect round 1 (Tavily, Chroma, yfinance, quant, TA) → sufficiency triage (`triage.py`) → follow-up search round 2 → draft (bear-first) → critique → revise → CIO delta → citation check → `TickerSynthesis`. |
| **reconcile_with_prior** | `reconciliation.py` | Finds the most recent prior ticker artifact and writes a short drift report (e.g. flipped verdicts). |
| **portfolio_synthesis**  | `synthesis.py`      | CIO-persona LLM → `PortfolioSynthesis`. Uses rolling correlation across tickers and the drift reports. |
| **persist**              | `persist.py`        | Writes artifacts to PostgreSQL, indexes markdown in ChromaDB, and logs each verdict with its price to `recommendation_log` ([track_record.py](../backend/app/research/track_record.py)). |
| **logger**               | `logger.py`         | Not a graph node. Tier-1 orchestration events go to `research_run_events` through a queue worker and out to SSE subscribers; Tier-2 payload logs (JSONL) go to local disk. |

### 5.4 REST API Endpoints ([router.py](../backend/app/research/router.py))

- `POST /research/trigger` — Spawns a background research task; returns `run_id`.
- `POST /research/resume/{run_id}` — Resumes a failed or cancelled run from its checkpoint.
- `POST /research/cancel/{run_id}` — Cancels an active run.
- `GET /research/status/{run_id}` — Status (`running`, `completed`, `failed`, `cancelled`) and failed sections.
- `GET /research/stream/{run_id}` — Live SSE stream; replays the stored backlog first.
- `GET /research/events/{run_id}` — Polling fallback for the event history (`after` cursor).
- `GET /research/logs/{run_id}` — Tier-2 JSONL logs straight from disk, for debugging.
- `GET/PATCH/DELETE /research/runs[/{run_id}]` — Run history, rename, delete.
- `POST /research/schedule`, `GET /research/schedules`, `DELETE /research/schedules/{id}` — Cron schedules.
- `GET /research/recommendations` — Latest verdict per ticker in the portfolio watchlist.
- `GET /research/artifact/{run_id}/{type}` — Report markdown and evidence pack.

Prompts are Markdown files in [prompts/research/](../backend/app/prompts/research/), loaded by thin builders in [research/prompts/](../backend/app/research/prompts/):

| Prompt            | Persona                    | Key Requirements                                      |
| ----------------- | -------------------------- | ----------------------------------------------------- |
| `macro_*`         | Macroeconomist             | `[id]` citations for every market driver claim         |
| `sector_*`        | Sector analyst             | Indian industry trends, tailwinds/headwinds, policy    |
| `ticker_*`        | Buy-side equity analyst, critic, CIO | Numeric bear case, strict confidence scores, kill-the-company risk |
| `portfolio_*`     | Chief Investment Officer   | Allocation adjustments, correlation risk, top picks    |

`research/prompts/__init__.py` exports `format_evidence_pack(pack)` which serializes evidence
items with stable citation IDs (e.g. `[news_a1b2c3d4]`, `[mkt_f1e2d3c4]`).

### 5.5 Research Store ([store.py](../backend/app/research/store.py))

- **`save_artifact(…)` / `save_research_artifact(…)`** — Write to the `artifacts` table (the source of truth) and index in ChromaDB; an indexing failure does not roll back the row.
- **`search_prior_artifacts(query, …)`** — Semantic vector search in Chroma;
  returns `EvidenceItem` objects (`type="prior_artifact"`) for consumption in
  future research runs.

### 5.6 Research Router ([router.py](../backend/app/research/router.py))

`POST /research/trigger` spawns an asyncio task registered in `_ACTIVE_TASKS`
(used for cancellation). The run's row in `research_runs` holds its status and
errors, and the graph is compiled with the Postgres checkpointer so
`/resume` continues from the last finished step. Scheduled runs do not go
through the web process: the **worker** ([worker.py](../backend/app/worker.py))
polls `research_schedules` every minute via [scheduler.py](../backend/app/research/scheduler.py)
and runs the graph itself. [cli.py](../backend/app/cli.py) offers the same run
and resume for system cron.

---

## 6. Supporting Backend Modules

### 6.1 Market Data ([market_data/](../backend/app/market_data/))

**Data flow:** every router, tool and graph node calls `market_data()`
([service.py](../backend/app/market_data/service.py)) → in-process TTL map →
PostgreSQL `market_snapshots` (90s quotes, 24h closed bars and fundamentals,
7d profiles) → **provider** (`YFinanceProvider` via `asyncio.to_thread`) behind
a concurrency limit and minimum call spacing. Concurrent requests for the same
key share one upstream call.

Key files:
- [service.py](../backend/app/market_data/service.py) — `MarketDataService`, `market_data()`, `set_market_data()` (tests)
- [provider.py](../backend/app/market_data/provider.py) — `YFinanceProvider` implementing `MarketDataProvider` protocol
- [cache.py](../backend/app/market_data/cache.py) — `get_cached()` / `put_cache()` with PostgreSQL upsert
- [resolver.py](../backend/app/market_data/resolver.py) — free-text → NSE/BSE asset resolution
- [schemas.py](../backend/app/market_data/schemas.py) — `MarketQuote`, `HistoricalBar`, `Asset`, `FundamentalsSnapshot`
- [router.py](../backend/app/market_data/router.py) — REST endpoints under `/tools/`

### 6.2 Search ([search/](../backend/app/search/))

- [client.py](../backend/app/search/client.py) — Tavily API integration with DB-backed cache (`snapshot_type="search_snapshot"`). Produces `EvidenceItem` objects with stable IDs (`news_<8-hex-sha256(url)>`).
- [tools.py](../backend/app/search/tools.py) — `web_search_tool` for the agent.
- [stocks_router.py](../backend/app/search/stocks_router.py) — `GET /search/stocks`, autocomplete through `resolve_instrument` over the `instruments` table ([instruments/](../backend/app/instruments/)).

### 6.3 Portfolio ([portfolio/](../backend/app/portfolio/))

- [router.py](../backend/app/portfolio/router.py) / [schemas.py](../backend/app/portfolio/schemas.py) — Endpoints and their response models.
- [service.py](../backend/app/portfolio/service.py) — Holdings, quotes, valued portfolio, `get_ticker_recommendation()` (latest ticker artifact).
- [repository.py](../backend/app/portfolio/repository.py) — Queries on portfolios, holdings and artifacts.
- [tools.py](../backend/app/portfolio/tools.py) — `get_ticker_recommendation_tool` for the agent.

### 6.4 Portfolio Service ([portfolio/service.py](../backend/app/portfolio/service.py))

`replace_portfolio_from_csv()` handles CSV ingestion with **FIFO lot-matching**
([fifo.py](../backend/app/portfolio/fifo.py)): buy trades enqueue lots, sell
trades dequeue from the front, accumulating `realized_pnl`; splits are
supported and oversells produce warnings. Remaining lots give a weighted
`avg_cost`. It runs in a single DB transaction.

### 6.5 Portfolio Parser ([portfolio_parser.py](../backend/app/portfolio_parser.py))

Parses tradebook CSVs with header aliases for common broker exports. Maps
tickers to exchange symbols (`.NS`/`.BO`) via [instruments/identity.py](../backend/app/instruments/identity.py).
Returns a result with `holdings` and `errors: list[CsvFieldError]`.

### 6.6 Quant ([quant/](../backend/app/quant/))

Pure-Python quantitative finance (no pandas dependency):
- [lib.py](../backend/app/quant/lib.py) — `compute_returns`, `compute_volatility`, `compute_max_drawdown`, `compute_sharpe_ratio` (risk-free = 6.5% India 10Y), `compute_52w_distance`, `compute_correlation_matrix`, `compute_all_metrics`.
- [tools.py](../backend/app/quant/tools.py) — `compute_metrics_tool`: all metrics plus SMA-50, EMA-20 and RSI-14 in one call.

### 6.7 Technical Analysis ([ta/](../backend/app/ta/))

- [lib.py](../backend/app/ta/lib.py) — `compute_sma`, `compute_ema`, `compute_rsi` (Wilder's smoothing). Returns `list[float | None]` aligned with input bars. Exposed to the agent through `compute_metrics_tool`.

### 6.8 Evidence ([evidence/](../backend/app/evidence/))

- [schemas.py](../backend/app/evidence/schemas.py) — `EvidenceItem` (id, type, source, url, title, freshness, summary), `EvidencePack` (target, items, `item_ids` property).
- [lib.py](../backend/app/evidence/lib.py) — `validate_citations(text, pack)` extracts `[id]` tags via regex and checks against pack IDs. `compute_evidence_sufficiency_score()` scores completeness (0–100). Compliance audit logging to `paisa.compliance.audit`.

### 6.9 Briefing ([briefing/](../backend/app/briefing/))

- [service.py](../backend/app/briefing/service.py) — `get_briefing_data()`: market status (NSE hours), climate strip (Nifty 50, India VIX, holdings breadth, net P&L), action desk (high-confidence or shifted research recs, up to 5 cards), news carousel (deduplicated top 5).
- [router.py](../backend/app/briefing/router.py) — `GET /briefing/`.
- [schemas.py](../backend/app/briefing/schemas.py) — `BriefingResponse`, `ClimateData`, `ActionCard`, `NewsItem`, etc.

### 6.10 Watchlist ([watchlist/](../backend/app/watchlist/))

- [service.py](../backend/app/watchlist/service.py) — `get_watchlist()` returns the tickers for a specific watchlist. If `type="portfolio"`, it dynamically queries the user's holdings; if `type="custom"`, it queries `WatchlistItem`. Supports full CRUD (create, rename, delete) for custom watchlists and managing items.
- [router.py](../backend/app/watchlist/router.py) / [schemas.py](../backend/app/watchlist/schemas.py) — Endpoints and request/response models.
- [tools.py](../backend/app/watchlist/tools.py) — `list_watchlists_tool`, `get_watchlist_items_tool`.

### 6.11 LLM Provider ([llm/provider.py](../backend/app/llm/provider.py))

- Four providers: Groq, Gemini, Ollama and Ollama Cloud.
- **Roles** (`chat`, `title`, `commands`, `research_light`, `research_analysis`, `research_cio`) each have an ordered route from `LLM_ROUTE_*` (`title` borrows the chat route when unset); `model_for_role()` / `structured_for_role()` build the first configured model with the rest attached as fallbacks.
- `get_chat_model(…)` builds one client for an explicit provider/model (the chat model picker).
- Gemini calls inside a research run are paced and stop after a quota error (`gemini_run_guard`); local Ollama inference is capped at two concurrent calls.

---

## 7. Frontend Architecture

### 7.1 Stack

- **Framework:** React 19 + TypeScript
- **Build:** Vite (`@vitejs/plugin-react`), Vitest + Testing Library for tests
- **UI:** Mantine 9 (`@mantine/core`, `hooks`, `modals`, `notifications`), light and dark schemes
- **Data:** TanStack React Query over an `openapi-fetch` client typed from the generated OpenAPI schema
- **Key Libraries:** `react-router-dom` (routing), `lucide-react` (icons), `marked` + `dompurify` (sanitized markdown), TipTap (the chat composer's token editor)

### 7.2 Vite API Proxy ([vite.config.ts](../frontend/vite.config.ts))

All backend endpoints live under `/api/v1`; Vite proxies `/api` to `http://127.0.0.1:8000` (override with `API_PROXY_TARGET`).

### 7.3 App Shell Layout ([AppLayout.tsx](../frontend/src/components/AppLayout.tsx))

```
┌─────────────────────────────────────────────────────────┐
│                     Header                              │
│  (nav toggle, stock search, health, holdings, theme)    │
├──────────┬──────────────────────────┬───────────────────┤
│  Navbar  │    Main (routed page)    │  Aside            │
│          │                          │  (HoldingsPanel,  │
│  • Home  │                          │   collapsible)    │
│  • Chat  │                          │                   │
│  • Port- │                          │  Live quotes +    │
│    folio │                          │  sparklines for   │
│  • Rese- │                          │  held tickers     │
│    arch  │                          │                   │
│  • Lib.  │                          │                   │
│  • Sett. │                          │                   │
└──────────┴──────────────────────────┴───────────────────┘
```

**Navbar:** Mantine `NavLink`s for Home, Chat, Portfolio, Research, Library and Settings.

**Main Routes ([router.tsx](../frontend/src/router.tsx)):**
- **`/home`** — `HomePage`: `Briefing` (climate stats, action desk, news), recent conversations and a composer that starts a new chat.
- **`/chat` & `/chat/:sessionId`** — `ChatLayout` with `SessionList` (search, Pinned / Today / Yesterday / Previous 7 days / Older groups, archived view, rename, pin, archive, delete; Cmd/Ctrl+K focuses search, Cmd/Ctrl+Shift+O starts a new chat); `ChatPage` streams messages, tool calls and command cards.
- **`/portfolio`** — `PortfolioPage`: holdings tab (valued holdings, verdicts, tradebook upload) and watchlists tab.
- **`/research/:runId?`** — `ResearchPage`: run history, trigger and schedules; `RunView` folds the run's event stream into pipeline stages and per-ticker progress; `ReportDrawer` shows a report and its evidence.
- **`/library`** — `LibraryPage`: saved artifacts grouped by day.
- **`/settings`** — `SettingsPage`: model selection.

**Aside:** Collapsible `HoldingsPanel` (toggled from the header) with live prices, P&L % and sparklines.

### 7.4 Key Components

| Component                   | File                                                      | Purpose                                              |
| --------------------------- | --------------------------------------------------------- | ---------------------------------------------------- |
| **AppLayout**               | [AppLayout.tsx](../frontend/src/components/AppLayout.tsx) | Mantine `AppShell`: header, navbar, holdings aside |
| **StockSearch**             | [StockSearch.tsx](../frontend/src/components/StockSearch.tsx) | Stock autocomplete that opens a chat about the pick |
| **Briefing**                | [Briefing.tsx](../frontend/src/features/home/Briefing.tsx) | Morning briefing: climate strip, action desk, news |
| **HoldingsPanel**           | [HoldingsPanel.tsx](../frontend/src/features/home/HoldingsPanel.tsx) | Holdings with live prices, P&L % and sparklines |
| **ChatPage / Composer**     | [ChatPage.tsx](../frontend/src/features/chat/ChatPage.tsx), [Composer.tsx](../frontend/src/features/chat/Composer.tsx) | Streaming chat; TipTap composer with `/`, `$`, `@` tokens serialized to plain text by [mentions.ts](../frontend/src/features/chat/mentions.ts), lens chips, portfolio-aware placeholder |
| **SessionList**             | [SessionList.tsx](../frontend/src/features/chat/SessionList.tsx), [sessionGroups.ts](../frontend/src/features/chat/sessionGroups.ts) | Chat sidebar: search, date groups, pin/archive |
| **useChatStream**           | [useChatStream.ts](../frontend/src/features/chat/useChatStream.ts) | Chat SSE client and message assembly |
| **HoldingsTab / WatchlistsTab** | [HoldingsTab.tsx](../frontend/src/features/portfolio/HoldingsTab.tsx), [WatchlistsTab.tsx](../frontend/src/features/portfolio/WatchlistsTab.tsx) | Valued holdings with verdicts; watchlist CRUD |
| **ResearchPage / RunView**  | [ResearchPage.tsx](../frontend/src/features/research/ResearchPage.tsx), [RunView.tsx](../frontend/src/features/research/RunView.tsx) | Run list and live run view |
| **ReportDrawer**            | [ReportDrawer.tsx](../frontend/src/features/research/ReportDrawer.tsx) | Report markdown, verdict and evidence |
| **ScheduleModal / SchedulesModal** | [ScheduleModal.tsx](../frontend/src/features/research/ScheduleModal.tsx), [SchedulesModal.tsx](../frontend/src/features/research/SchedulesModal.tsx) | Create schedules from presets; list and delete them |

### 7.5 Frontend ↔ Backend Communication

The client is generated, not hand-written: `npm run gen:api` dumps the backend's
OpenAPI schema to `frontend/openapi.json` and generates
[schema.d.ts](../frontend/src/api/schema.d.ts) with `openapi-typescript`.
[client.ts](../frontend/src/api/client.ts) wraps `openapi-fetch`, and
[queries.ts](../frontend/src/api/queries.ts) holds the React Query hooks.
[types.ts](../frontend/src/api/types.ts) only aliases generated schemas and
describes research SSE events. CI runs `npm run check:api`, which fails if the
committed schema is out of date.

| Frontend Action          | Protocol    | Endpoint (under `/api/v1`)     |
| ------------------------ | ----------- | ------------------------------ |
| Send chat message        | SSE stream  | `POST /chat`                   |
| Chat sessions            | REST        | `/chat/sessions…`              |
| Upload tradebook CSV     | REST        | `POST /portfolio/upload`       |
| View holdings / valued   | REST        | `GET /portfolio`, `GET /portfolio/valued` |
| Refresh live quotes      | REST        | `GET /portfolio/quotes`        |
| Watchlists               | REST        | `/watchlists…`                 |
| Library                  | REST        | `/artifacts…`                  |
| Trigger / resume / cancel research | REST | `POST /research/trigger`, `/resume/{id}`, `/cancel/{id}` |
| Follow a research run    | SSE stream  | `GET /research/stream/{run_id}` |
| Run status               | REST        | `GET /research/status/{run_id}` |
| View research report     | REST        | `GET /research/artifact/…`     |
| Schedules                | REST        | `/research/schedule(s)…`       |
| Search stocks            | REST        | `GET /search/stocks`           |
| Load morning briefing    | REST        | `GET /briefing/`               |
| Model picker / health    | REST        | `GET /models`, `GET /health`   |

---

## 8. Data Flow Summary

### 8.1 Chat Flow

```
User types message
  → Frontend POST /api/v1/chat (SSE)
  → chat/service.py loads session history from chat_messages, saves the user message
  → chat/commands.match_command:
      - slash command → command graph → card envelope + text
      - otherwise     → chat/agent.py ReAct agent with portfolio-injected system prompt (+ lens section)
  → SequentialToolNode executes tools one at a time; results fed back to the LLM
  → Tokens, tool calls and results streamed as SSE
  → Assistant message (text, blocks, tool calls) saved to chat_messages
  → First reply on an untitled session: chat/titles.py titles it, SSE session_title
```

### 8.2 Portfolio Upload Flow

```
User uploads CSV
  → POST /api/v1/portfolio/upload
  → portfolio_parser.py: header aliases → row validation → exchange symbols
  → portfolio/fifo.py: FIFO lot-matching (buy lots queued, sell lots dequeued, splits applied)
  → Realized P&L calculated, net positions with weighted avg_cost determined
  → Atomic DB transaction: record import, replace holdings, ensure instruments
  → Response: UploadResult (imported count, holdings, warnings) or 400 UploadErrorResponse
```

### 8.3 Deep Research Flow

```
POST /api/v1/research/trigger (or a schedule fired by the worker)
  → research_runs row (running) + graph compiled with the Postgres checkpointer
  → planner: resolve watchlist → tickers + sectors (instruments cache + yfinance fallback)
  → collect_macro_sector → macro_synthesis → sector_synthesis
  → discover_screen → plan_tickers
  → research_ticker per ticker, in parallel:
      - collect: Tavily news, ChromaDB prior artifacts, yfinance quote + fundamentals, quant, TA
      - triage → follow-up search → draft → critique → revise → CIO → citation check
      → TickerSynthesis (recommendation, confidence, target price, bear case, kill-the-company risk)
  → reconcile_with_prior: drift vs the previous run
  → portfolio_synthesis: CIO LLM → PortfolioSynthesis (allocations, risk aggregates)
  → persist: artifacts → PostgreSQL + ChromaDB; verdicts → recommendation_log
  → run marked completed / failed / cancelled; events streamed throughout over SSE
```

### 8.4 Briefing Flow

```
GET /api/v1/briefing/
  → Market status check (NSE hours)
  → Concurrent fetch: Nifty 50, India VIX, holdings breadth, net P&L
  → Latest research artifacts → action cards (high confidence or shifted recs)
  → Top 5 deduplicated news items from evidence packs
  → BriefingResponse assembled and returned
```

---

## 9. Testing

Backend tests live in [backend/tests/](../backend/tests/) and run with `uv run pytest` from the repository root. They use a separate `scale_finance_test` database on the local Postgres and make no LLM or paid API calls (market data and search are faked). Frontend tests run with `npm test` (Vitest). CI ([.github/workflows/](../.github/workflows/)) runs ruff, pytest, eslint, prettier, Vitest, `check:api` and the build.

| Test File / Folder            | Coverage Area                        |
| ----------------------------- | ------------------------------------ |
| `test_api_shapes.py`          | Response models and JSON shapes of portfolio, watchlist, artifacts and research endpoints |
| `test_chat_endpoint.py`       | SSE chat streaming, event parsing    |
| `test_agent_graph.py`         | Tool-card summaries of tool output   |
| `test_graph_routing.py`       | Chat model construction per provider |
| `test_portfolio_endpoints.py` | Portfolio upload and read endpoints  |
| `test_portfolio_parser.py`    | CSV parsing, ticker normalization    |
| `test_briefing.py`            | Briefing service                     |
| `test_compare.py`             | `/compare` input parsing             |
| `test_deep_research.py`       | Research pipeline                    |
| `test_scheduler_sync.py`      | Schedule table → scheduler sync      |
| `test_instrument_resolver.py`, `test_search_client.py` | Instrument resolution, Tavily client |
| `market_data/`                | Cache, resolver, tools, `/tools` endpoints |
| `unit/`                       | FIFO, quant/TA libs, identity, LLM routing, ticker fan-out, track record, eval harness |

---

## 10. Key Dependencies

### Backend (Python 3.11+)

| Package                 | Purpose                             |
| ----------------------- | ----------------------------------- |
| `fastapi[standard]`     | Web framework + Uvicorn             |
| `langgraph`             | Agent and research graph orchestration |
| `langgraph-checkpoint-postgres` | Resumable research runs     |
| `langchain` / `langchain-core` | Tool and model abstractions  |
| `langchain-groq`        | Groq Cloud LLM provider             |
| `langchain-google-genai`| Gemini LLM provider                 |
| `langchain-ollama`      | Ollama and Ollama Cloud providers   |
| `langchain-chroma`      | ChromaDB vector store integration   |
| `sqlalchemy[asyncio]`   | Async ORM                           |
| `asyncpg`               | PostgreSQL async driver             |
| `alembic`               | Database migrations                 |
| `apscheduler`           | Cron schedules for research runs    |
| `yfinance`              | Market data from Yahoo Finance      |
| `tavily-python`         | Web search API                      |
| `httpx`                 | Async HTTP client                   |
| `tenacity`              | Retry logic                         |
| `chromadb`              | Vector database                     |
| `pydantic` / `pydantic-settings` | Data validation + config    |

### Frontend (Node.js)

| Package               | Purpose                           |
| ---------------------- | --------------------------------- |
| `react` / `react-dom`  | UI framework                      |
| `react-router-dom`     | Routing                           |
| `@mantine/*`           | Component library and theming     |
| `@tanstack/react-query`| Server state and caching          |
| `openapi-fetch` / `openapi-typescript` | Typed API client generated from the backend schema |
| `vite` / `vitest`      | Build tool, dev server, tests     |
| `lucide-react`         | Icon library                      |
| `marked` / `dompurify` | Markdown rendering, sanitized     |
| `typescript`           | Type safety                       |
