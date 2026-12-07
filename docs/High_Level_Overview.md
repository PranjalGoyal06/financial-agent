# High Level Overview — SCALE Finance Agent (`dev/`)

> **PAISA** — Portfolio Advisor and Investment Strategist Agent.
> A portfolio-aware investment intelligence system with a React chat UI, a
> FastAPI backend, a LangGraph ReAct agent, and a multi-stage deep research
> pipeline.

This document covers the `dev/` workspace. The `main/` workspace is a separate
reference worktree and is not modified during normal development.

---

## 1. Repository Layout

```
dev/
├── backend/
│   ├── app/                    # FastAPI application package
│   │   ├── main.py             # App entry point, endpoints, SSE streaming
│   │   ├── graph.py            # LangGraph ReAct chat agent
│   │   ├── checkpointer.py     # LangGraph checkpointer (AsyncPostgresSaver) instance
│   │   ├── config.py           # Pydantic Settings (env vars)
│   │   ├── db.py               # Async SQLAlchemy engine, session factory
│   │   ├── models.py           # ORM models (User, Portfolio, Holdings, …)
│   │   ├── schemas.py          # API request/response Pydantic models
│   │   ├── portfolio_parser.py # Tradebook CSV parser (Zerodha / Groww / generic)
│   │   ├── portfolio_service.py# Portfolio CRUD + FIFO lot-matching
│   │   ├── agents/reactive/    # (reserved — agent logic lives in graph.py)
│   │   ├── compare/            # /compare slash command subgraph
│   │   ├── create_artifact/    # /create-artifact slash command subgraph
│   │   ├── llm/                # LLM provider factory (Groq / Ollama)
│   │   ├── market_data/        # Quotes, history, resolver, cache, REST router
│   │   ├── search/             # Tavily web search client, cache, local stock search router
│   │   ├── portfolio/          # Portfolio query helpers + agent tools
│   │   ├── quant/              # Quantitative metrics (returns, vol, Sharpe, …)
│   │   ├── ta/                 # Technical analysis (SMA, EMA, RSI)
│   │   ├── evidence/           # Evidence schemas, citation validation, compliance
│   │   ├── research/           # Deep research pipeline (graph, nodes, prompts, store)
│   │   ├── briefing/           # Morning briefing service + router
│   │   └── watchlist/          # Watchlist service (union of holdings + watched)
│   └── tests/                  # pytest suite
├── frontend/
│   ├── src/
│   │   ├── main.tsx            # React entry point
│   │   ├── App.tsx             # App routing shell, sidebar layout, portfolio drawer
│   │   ├── pages/
│   │   │   ├── Home.tsx        # Default landing page with briefing and chat entry
│   │   │   └── ChatPage.tsx    # Dedicated persistent chat experience (`/chat/:id`)
│   │   ├── components/         # Reusable UI components (e.g., StockSearch.tsx)
│   │   ├── PortfolioZone.tsx   # Portfolio dashboard tab
│   │   ├── BriefingZone.tsx    # Morning briefing tab
│   │   ├── features/research/  # Research orchestration graph viewer
│   │   ├── styles.css          # Core app styles
│   │   └── figma-styles.css    # Figma-exported design tokens
│   ├── vite.config.ts          # Dev server + API proxy
│   └── package.json
├── docs/                       # Project documentation
├── sample_imports/             # Sample CSV tradebooks for testing
├── docker-compose.yml          # Postgres + ChromaDB containers
├── pyproject.toml              # Python project metadata + dependencies
└── .env                        # Local environment variables
```

---

## 2. Infrastructure & Configuration

### 2.1 Docker Compose Services

| Service      | Image                    | Port        | Purpose                       |
| ------------ | ------------------------ | ----------- | ----------------------------- |
| **postgres** | `postgres:16-alpine`     | `5432:5432` | Primary data store            |
| **chroma**   | `chromadb/chroma:0.5.23` | `8001:8000` | Vector store for research RAG |

### 2.2 Environment Variables ([config.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/config.py))

| Variable          | Default                                           | Purpose                             |
| ----------------- | ------------------------------------------------- | ----------------------------------- |
| `DATABASE_URL`    | `postgresql+asyncpg://…@127.0.0.1:5432/scale_finance` | Async Postgres connection       |
| `LLM_PROVIDER`    | `groq`                                            | `groq`, `gemini`, `ollama_cloud`, or `ollama` |
| `GROQ_API_KEY`    | —                                                 | Groq Cloud API key                  |
| `GROQ_MODEL`      | —                                                 | Groq model override                 |
| `GEMINI_API_KEY`  | —                                                 | Google Gemini API key               |
| `GEMINI_MODEL`    | `gemini-2.0-flash`                                | Gemini model name                   |
| `OLLAMA_BASE_URL` | `http://localhost:11434`                           | Local Ollama endpoint               |
| `OLLAMA_MODEL`    | `gemma4:e4b`                                      | Ollama model name                   |
| `OLLAMA_CLOUD_BASE_URL` | —                                           | Remote Ollama Cloud endpoint        |
| `OLLAMA_CLOUD_MODEL`    | `nemotron`                                  | Ollama Cloud model name             |
| `OLLAMA_CLOUD_API_KEY`  | —                                           | Remote Ollama Cloud API key         |
| `TAVILY_API_KEY`  | —                                                 | Tavily web search API key           |
| `CHROMA_HOST`     | `localhost`                                        | ChromaDB host                       |
| `CHROMA_PORT`     | `8001`                                             | ChromaDB port                       |
| `cors_origins`    | `localhost:5173`, `127.0.0.1:5173`                 | Allowed CORS origins                |

---

## 3. Backend Architecture

### 3.1 FastAPI Application ([main.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/main.py))

**Lifespan:** On startup calls `init_db()` to create all tables.

**API Endpoints:**

| Method   | Path                          | Purpose                                               |
| -------- | ----------------------------- | ----------------------------------------------------- |
| `GET`    | `/api/health`                     | Health check + runtime info                           |
| `POST`   | `/api/chat`                       | SSE-streamed chat with the ReAct agent                |
| `GET`    | `/api/chat/sessions`              | List persistent chat sessions                         |
| `POST`   | `/api/chat/sessions`              | Create a new persistent chat session                  |
| `GET`    | `/api/chat/sessions/{id}`         | Load historical messages for a chat session           |
| `GET`    | `/api/portfolio`                  | Raw portfolio holdings for a user                     |
| `GET`    | `/api/portfolio/quotes`           | Live quotes + sparklines for held tickers             |
| `GET`    | `/api/portfolio/valued`           | Full valued portfolio with P&L + research recs        |
| `POST`   | `/api/portfolio/upload`           | Tradebook CSV upload → FIFO lot-matching → save       |
| `GET`    | `/api/tools/resolve-asset`        | Free-text → NSE/BSE ticker resolution *(market_data)* |
| `GET`    | `/api/tools/quote`                | Cached stock price snapshot *(market_data)*            |
| `GET`    | `/api/tools/historical-data`      | Cached OHLCV bars *(market_data)*                      |
| `GET`    | `/api/search/stocks`          | Local CSV-based stock autocomplete search              |
| `POST`   | `/api/research/trigger`           | Kick off async deep research run                      |
| `GET`    | `/api/research/status/{run_id}`   | Poll research run status                              |
| `GET`    | `/api/research/stream/{run_id}`   | Live SSE stream for a research run with backlog replay|
| `GET`    | `/api/research/events/{run_id}`   | Poll research run event history (fallback)            |
| `GET`    | `/api/research/runs`              | Retrieve history of all research runs            ç     |
| `PATCH`  | `/api/research/runs/{run_id}`     | Rename a historical research run                      |
| `DELETE` | `/api/research/runs/{run_id}`     | Delete a historical research run                      |
| `POST`   | `/api/research/schedule`          | Schedule a recurring research run via APScheduler     |
| `GET`    | `/api/research/schedules`         | List active research schedules                        |
| `GET`    | `/api/research/recommendations`   | Latest ticker recommendations from research           |
| `GET`    | `/api/research/artifact/{run_id}/{type}` | Fetch a stored research report             |
| `GET`    | `/api/research/track-record`      | Logged verdicts scored vs Nifty 50 (hit rate, calibration) |
| `GET`    | `/api/research/track-record/{ticker}` | Every scored verdict on one ticker                |
| `GET`    | `/api/briefing/`                  | Generate morning briefing                             |

**SSE Chat Protocol** (`POST /api/chat`):
The chat endpoint returns a `text/event-stream` with these event types:
- `run_start` — agent invocation begun
- `token` — incremental LLM token
- `tool_call` — tool invocation with name + args
- `tool_result` — tool output (status + data)
- `error` — error during processing
- `final` — stream complete

The endpoint accepts the raw FastAPI `Request` object and monitors `await raw_request.is_disconnected()`. If the client aborts the HTTP stream via `AbortController` (or submits a new prompt to auto-interrupt), the backend cleanly halts graph iteration and LLM token generation immediately. Partial generated content is preserved in the frontend message history, and running tool calls transition to an interrupted status.

### 3.2 Database Layer

**Engine & Sessions** ([db.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/db.py)):
- Async SQLAlchemy engine with `NullPool` and `pool_pre_ping`.
- `AsyncSessionLocal` factory; `get_session()` FastAPI dependency.

**ORM Models** ([models.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/models.py)):

| Model                  | Table                | Key Columns                                                                 |
| ---------------------- | -------------------- | --------------------------------------------------------------------------- |
| **UserModel**          | `users`              | `id` (str PK), `created_at`                                                |
| **PortfolioModel**     | `portfolios`         | `user_id` FK, `name`, `realized_pnl`, timestamps                           |
| **PortfolioImportModel** | `portfolio_imports` | `portfolio_id` FK, `source_filename`, `status`, `imported_count`, `rejected_count` |
| **HoldingModel**       | `holdings`           | `portfolio_id`/`import_id` FKs, `raw_ticker`, `canonical_ticker`, `exchange`, `asset_class`, `quantity`, `avg_cost`, `currency`, `purchase_date` |
| **MarketSnapshotModel** | `market_snapshots`  | `ticker`, `snapshot_type`, `params_hash` (unique), `payload_json`, `provider`, `fresh_until` |
| **InstrumentModel**    | `instruments`        | `ticker` PK, `name`, `exchange`, `sector`, `industry`, `asset_class`, `aliases` (JSON) |
| **WatchlistModel**     | `watchlists`         | `id`, `user_id` FK, `name`, `slug`, `type` (`portfolio`, `custom`), timestamps |
| **WatchlistItem**      | `watchlist_items`    | `id`, `watchlist_id` FK, `canonical_ticker`, `exchange`                               |
| **ResearchRunModel**   | `research_runs`      | `id`, `user_id`, `watchlist_id` FK, `title`, `status` (`running`, `completed`, `failed`), `started_at`, `completed_at`, `error_message` |
| **ResearchRunEventModel**| `research_run_events`| `id`, `run_id` FK, `node`, `event_type`, `payload_json` (JSONB), `timestamp` |
| **ResearchScheduleModel**| `research_schedules` | `id`, `user_id`, `cron_expression`, `is_active`, `created_at`              |
| **ResearchArtifact**   | `research_artifacts` | `run_id` FK, `artifact_type` (macro/sector/ticker/portfolio), `target`, `content_markdown`, `evidence_pack_json`, `recommendation`, `confidence_score` |

---

## 4. LangGraph Unified Chat Agent ([graph.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/graph.py))

The primary chat interaction is orchestrated by a unified `MasterGraph` (StateGraph) that routes inputs dynamically based on the presence of a `/` slash command.

### Architecture & Routing
The `MasterState` tracks conversation messages and an optional `slash_command` string (e.g., `compare`, `create_artifact`, `recommend`). A router node intercepts the input and conditionally directs the flow:
- If a slash command is detected, execution is routed to a specialized subgraph (e.g., `compare_graph`, `create_artifact_graph`, `recommend_graph`).
- If it's a standard query, execution routes to the default `paisa_agent` (a ReAct agent built with `create_react_agent`).
- Specialized subgraphs process their custom logic, append a final `AIMessage` with tool output to the state, and transition back to `__end__`.

This unified structure ensures all interactions — whether standard chat or specialized slash commands — are persisted sequentially to the conversation history by a single `AsyncPostgresSaver` checkpointer.

### Context Management
Conversation history is maintained automatically using LangGraph's checkpointer. State size is managed dynamically using `trim_messages` inside a `state_modifier` hook for the default `paisa_agent`, which keeps the context window constrained to a maximum token count (e.g., 8000 tokens) before it reaches the LLM, while fully preserving the immutable conversation log in PostgreSQL.

### System Prompt
For the `paisa_agent`, the system prompt is injected at runtime with `{portfolio_context}` — the user's current holdings formatted as a markdown table. The agent persona is **PAISA** (Portfolio Advisor and Investment Strategist Agent).

### Agent Tools (14 tools)

| Category        | Tool                              | Source Module       |
| --------------- | --------------------------------- | ------------------- |
| **Market Data** | `resolve_asset_tool`              | `market_data/tools` |
|                 | `get_quote_tool`                  | `market_data/tools` |
|                 | `get_historical_data_tool`        | `market_data/tools` |
|                 | `get_fundamentals_tool`           | `market_data/tools` |
| **Search**      | `web_search_tool`                 | `search/tools`      |
| **Quant**       | `compute_returns_tool`            | `quant/tools`       |
|                 | `compute_volatility_tool`         | `quant/tools`       |
|                 | `compute_max_drawdown_tool`       | `quant/tools`       |
|                 | `compute_sharpe_ratio_tool`       | `quant/tools`       |
|                 | `compute_52w_distance_tool`       | `quant/tools`       |
| **Tech Analysis**| `compute_sma_tool`               | `ta/tools`          |
|                 | `compute_ema_tool`                | `ta/tools`          |
|                 | `compute_rsi_tool`                | `ta/tools`          |
| **Research**    | `get_ticker_recommendation_tool`  | `portfolio/tools`   |

### Execution Flow

```
User message → LLM Agent Node
                  ├── (has tool_calls) → SequentialToolNode → back to LLM
                  └── (no tool_calls)  → END (final response)
```

The LLM decides autonomously which tools to invoke and may loop through
multiple tool-call rounds before producing a final response.

---

## 5. Deep Research Pipeline ([research/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/))

A multi-stage LangGraph `StateGraph` that produces structured investment
research reports with evidence-backed citations.

### 5.1 State Schema ([state.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/state.py))

**`ResearchState(TypedDict)`** tracks:
- **Targets:** `tickers`, `sectors`, `ticker_to_sector` mapping
- **Evidence packs:** `macro_evidence`, `sector_evidence` (dict), `ticker_evidence` (dict), `portfolio_evidence`
- **Synthesis outputs:** `macro_synthesis`, `sector_synthesis` (dict), `ticker_synthesis` (dict), `portfolio_synthesis`
- **Metadata:** `run_id`, `user_id`, `errors`
- **Orchestration Configuration:** `async_execution` (bool)

Concurrent state updates use `Annotated[dict, merge_dict]` and
`Annotated[list, append_list]` reducers.

### 5.2 Pipeline Graph ([graph.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/graph.py))

```
START → plan_macro_sector → collect_macro_sector → discover_screen 
      → plan_tickers → collect_tickers_round1 → evidence_triage 
      → collect_tickers_round2 → macro_synthesis → sector_synthesis 
      → ticker_synthesis (5-step) → reconcile_with_prior 
      → portfolio_synthesis → persist → END
```

Fourteen nodes, executed sequentially. Intra-node parallelism (fan-out across
tickers and sectors) is managed dynamically by checking the `async_execution` state flag and falling back to sequential execution (via `run_concurrently` in `utils.py`) if parallel processing is toggled off (e.g. for local model stability).

### 5.3 Node Details ([nodes/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/nodes/))

| Node                     | File                | What It Does                                                                                  |
| ------------------------ | ------------------- | --------------------------------------------------------------------------------------------- |
| **plan_macro_sector**    | `planner.py`        | Resolves user's watchlist → initial sectors. Caches instrument metadata. |
| **collect_macro_sector** | `collection.py`     | Gathers Tavily macro/sector news using LLM-generated search queries. |
| **discover_screen**      | `discovery.py`      | Identifies off-watchlist candidates via Nifty 500 price screening and LLM macro/sector spillover extraction. Grades candidates. |
| **plan_tickers**         | `planner.py`        | Merges watchlisted tickers + discovered tickers into a final ticker list and maps sectors. |
| **collect_tickers_round1** | `collection.py`   | Parallel evidence gathering via Tavily, Chroma DB, yfinance, quant metrics, and TA indicators. |
| **evidence_triage**      | `triage.py`         | Enforces `compute_evidence_sufficiency_score()` as a hard gate. Generates targeted follow-up queries using local LLMs. |
| **collect_tickers_round2** | `collection.py`   | Executes follow-up Tavily queries from triage. |
| **macro_synthesis**      | `synthesis.py`      | LLM structured output → `MacroSynthesis`. Citation validation against evidence pack. |
| **sector_synthesis**     | `synthesis.py`      | Parallel LLM calls per sector → `SectorSynthesis`. Citation validation. |
| **ticker_synthesis**     | `synthesis.py`      | 5-step pipeline: Draft (bear-first) → Critique (red-team) → Revise → Frontier Judgment (CIO override with Ollama Cloud fallback) → Return `TickerSynthesis`. |
| **reconcile_with_prior** | `reconciliation.py` | Queries Chroma for most recent prior ticker artifact. LLM generates a short drift report (e.g., flipped recommendations) stored in state. |
| **portfolio_synthesis**  | `synthesis.py`      | CIO-persona LLM → `PortfolioSynthesis`. Computes rolling correlation across tickers on the fly. Ingests drift reports. |
| **persist**              | `persist.py`        | Writes all artifacts to PostgreSQL and indexes markdown in ChromaDB. |
| **logger**               | `logger.py`         | System-level logging: Tier-1 orchestration events securely committed to PostgreSQL via a global worker queue. Tier-2 granular payload logging (JSONL) buffered and written to local disk. |

### 5.4 REST API Endpoints ([router.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/router.py))

- `POST /api/research/trigger` — Spawns async background research task.
- `GET /api/research/status/{run_id}` — Returns status (`running`, `completed`, `failed`).
- `GET /api/research/stream/{run_id}` — Live SSE stream emitting Tier-1 orchestration events and Tier-2 string hints (console events).
- `GET /api/research/logs/{run_id}` — Returns Tier-2 granular JSONL logs (LLM prompts, raw tool calls) straight from disk for terminal debugging.
- `GET /api/research/recommendations` — Latest ticker recommendations.
- `GET /api/research/artifact/{run_id}/{type}` — Fetch report & evidence pack.
- `GET /api/research/track-record` — `TrackRecordSummary`: hit rate and mean excess return per verdict and horizon, a confidence calibration table, and the list of scored tickers.
- `GET /api/research/track-record/{ticker}` — `TickerTrackRecord`: each logged verdict on one ticker with its 1/3/6-month outcomes.

| File           | Persona                    | Key Requirements                                      |
| -------------- | -------------------------- | ----------------------------------------------------- |
| `macro.py`     | Macroeconomist             | `[id]` citations for every market driver claim         |
| `sector.py`    | Sector analyst             | Indian industry trends, tailwinds/headwinds, policy    |
| `ticker.py`    | Buy-side equity analyst    | Numeric bear case, strict confidence scores, kill-the-company risk |
| `portfolio.py` | Chief Investment Officer   | Allocation adjustments, correlation risk, top picks    |

`__init__.py` exports `format_evidence_pack(pack)` which serializes evidence
items with stable citation IDs (e.g. `[news_a1b2c3d4]`, `[mkt_f1e2d3c4]`).

### 5.5 Research Store ([store.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/store.py))

- **`save_research_artifact(…)`** — Dual-writes to PostgreSQL + ChromaDB.
- **`search_prior_artifacts(query, …)`** — Semantic vector search in Chroma;
  returns `EvidenceItem` objects (`type="prior_artifact"`) for consumption in
  future research runs.

### 5.6 Research Router ([router.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/router.py))

`POST /api/research/trigger` spawns an async background task. Run status is tracked
in-memory (`RUN_STATUS` dict) with DB fallback after server restarts.

### 5.7 Track Record ([track_record.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/track_record.py), [scoring.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/research/scoring.py))

- **`track_record.py`** — At the end of a run, writes one `recommendation_log`
  row per ticker verdict (recommendation, confidence, target, quote, date).
- **`scoring.py`** — Deterministic, LLM-free scorer over `recommendation_log`.
  Pulls split-adjusted daily history for each ticker and `^NSEI` through
  `MarketDataService`, computes stock, benchmark and excess return at 1, 3 and
  6 months (elapsed horizons only), judges each call right or wrong, and
  aggregates by verdict, horizon and confidence bucket. The scoring rule lives
  in `docs/DECISIONS.md`. Scores are computed on request, not stored.
- **Frontend** — `features/research/TrackRecord.tsx`, a "Track record" view on
  the Research page beside the run view.

---

## 6. Supporting Backend Modules

### 6.1 Market Data ([market_data/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/))

**Data flow:** Free-text query → **resolver** (yfinance search + heuristic
scoring, India-only filter) → **provider** (`YFinanceProvider` via
`asyncio.to_thread`) → **cache** (PostgreSQL `market_snapshots` with SHA-256
param hash, 90s quote TTL, 24h historical TTL for closed sessions) → response.

Key files:
- [resolver.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/resolver.py) — `resolve_asset()`, heuristic confidence scoring
- [provider.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/provider.py) — `YFinanceProvider` implementing `MarketDataProvider` protocol
- [cache.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/cache.py) — `get_cached()` / `put_cache()` with PostgreSQL upsert
- [schemas.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/schemas.py) — `MarketQuote`, `HistoricalBar`, `Asset`, `FundamentalsSnapshot`
- [router.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/market_data/router.py) — REST endpoints under `/tools/`

### 6.2 Search ([search/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/search/))

- [client.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/search/client.py) — Tavily API integration with DB-backed cache (20-min TTL, `snapshot_type="search_snapshot"`). Produces `EvidenceItem` objects with stable IDs (`news_<8-hex-sha256(url)>`).
- [tools.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/search/tools.py) — `web_search_tool` for the agent.
- [stocks_router.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/search/stocks_router.py) — `GET /api/search/stocks` serving in-memory stock autocomplete from `data/stocks.json` for the frontend search bar.

### 6.3 Portfolio ([portfolio/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/portfolio/))

- [lib.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/portfolio/lib.py) — `get_ticker_recommendation()` queries latest `ResearchArtifact` for a ticker.
- [tools.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/portfolio/tools.py) — `get_ticker_recommendation_tool` for the agent.

### 6.4 Portfolio Service ([portfolio_service.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/portfolio_service.py))

Handles CSV ingestion with **FIFO lot-matching**: buy trades enqueue lots, sell
trades dequeue from front, accumulating `realized_pnl`. Remaining positions
produce weighted `avg_cost`. Operates atomically within a single DB transaction.

### 6.5 Portfolio Parser ([portfolio_parser.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/portfolio_parser.py))

Parses tradebook CSVs with header auto-detection. Normalizes tickers (strips
`.NS`/`.BO` suffixes, applies corporate renames via `TICKER_RENAMES`). Returns
`ParseResult` with `holdings: list[ParsedHolding]` and `errors: list[CsvFieldError]`.

### 6.6 Quant ([quant/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/quant/))

Pure-Python quantitative finance (no pandas dependency):
- [lib.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/quant/lib.py) — `compute_returns`, `compute_volatility`, `compute_max_drawdown`, `compute_sharpe_ratio` (risk-free = 6.5% India 10Y), `compute_52w_distance`, `compute_correlation_matrix`, `compute_all_metrics`.
- [tools.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/quant/tools.py) — 5 `@tool` wrappers.

### 6.7 Technical Analysis ([ta/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/ta/))

- [lib.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/ta/lib.py) — `compute_sma`, `compute_ema`, `compute_rsi` (Wilder's smoothing). Returns `list[float | None]` aligned with input bars.
- [tools.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/ta/tools.py) — 3 `@tool` wrappers.

### 6.8 Evidence ([evidence/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/evidence/))

- [schemas.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/evidence/schemas.py) — `EvidenceItem` (id, type, source, url, title, freshness, summary), `EvidencePack` (target, items, `item_ids` property).
- [lib.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/evidence/lib.py) — `validate_citations(text, pack)` extracts `[id]` tags via regex and checks against pack IDs. `compute_evidence_sufficiency_score()` scores completeness (0–100). `apply_price_shock()` and `compute_scenario_ev()` for scenario analysis. Compliance audit logging to `paisa.compliance.audit`.

### 6.9 Briefing ([briefing/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/briefing/))

- [service.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/briefing/service.py) — `get_briefing_data()`: market status (NSE hours), climate strip (Nifty 50, India VIX, holdings breadth, net P&L), action desk (high-confidence or shifted research recs, up to 5 cards), news carousel (deduplicated top 5).
- [router.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/briefing/router.py) — `GET /api/briefing/`.
- [schemas.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/briefing/schemas.py) — `BriefingResponse`, `ClimateData`, `ActionCard`, `NewsItem`, etc.

### 6.10 Watchlist ([watchlist/](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/watchlist/))

- [service.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/watchlist/service.py) — `get_watchlist()` returns the tickers for a specific watchlist. If `type="portfolio"`, it dynamically queries the user's holdings; if `type="custom"`, it queries `WatchlistItem`. Supports full CRUD (create, rename, delete) for custom watchlists and managing items.

### 6.11 LLM Provider ([llm/provider.py](file:///Users/pranjal/Projects/financial-agent/dev/backend/app/llm/provider.py))

- `get_chat_model(temperature, streaming, provider, model)` — Returns `ChatGroq` or `ChatOllama` based on config.
- `get_structured_model(schema, …)` — Wraps chat model with `.with_structured_output(schema)` for research synthesis nodes.

---

## 7. Frontend Architecture

### 7.1 Stack

- **Framework:** React 18 + TypeScript
- **Build:** Vite 6 (`@vitejs/plugin-react`)
- **Styling:** Vanilla CSS with Figma-exported design tokens
- **Key Libraries:** `@xyflow/react` (graph viz), `lucide-react` (icons), `marked` (markdown rendering), `clsx` + `tailwind-merge` (class utilities)

### 7.2 Vite API Proxy ([vite.config.ts](file:///Users/pranjal/Projects/financial-agent/dev/frontend/vite.config.ts))

All backend endpoints are prefixed with `/api` and globally proxied to `http://127.0.0.1:8000` via Vite's `server.proxy` configuration.

### 7.3 App Shell Layout ([App.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/App.tsx))

```
┌─────────────────────────────────────────────────────────┐
│                     Top Header Bar                      │
│  (search bar, portfolio button, user profile)           │
├──────────┬──────────────────────────┬───────────────────┤
│  Left    │    Main Workspace        │  Right Drawer     │
│  Sidebar │                          │  (Portfolio Quick  │
│  (272px) │  Tabs: Chat | Portfolio  │   View, 340px,    │
│          │        | Research        │   collapsible)     │
│  • Logo  │                          │                    │
│  • Nav   │                          │  Live quotes +     │
│  • CSV   │                          │  sparklines for    │
│    Upload│                          │  held tickers      │
│  • Status│                          │                    │
└──────────┴──────────────────────────┴───────────────────┘
```

**Left Sidebar:** Logo ("PAISA"), nav links (Home/Chat, Portfolio, Research,
Artifacts, Settings), tradebook CSV upload box with validation status, backend
connectivity indicator.

**Main Workspace Routes (`<Routes>`):**
- **`/home`** — Landing page featuring `BriefingZone` (climate stats, action desk, news carousel), recent conversations grid, and a prompt composer to initiate new chat sessions.
- **`/chat` & `/chat/:id`** — `ChatLayout`: Full chat history browser with a sidebar of past sessions. Main view shows message streams, `ToolCallCard` components, and Markdown rendering.
- **`/portfolio`** — `PortfolioZone`: summary cards, holdings table with AI stance pills and confidence bars.
- **`/research`** — `ResearchLayout`: orchestration graph viewer (React Flow DAG), run history sidebar, node details panel, evidence drawer.
- **`/library`** — `LibraryZone`: saved artifacts.
- **`/settings`** — `SettingsZone`: model selection and API keys.

**Right Drawer:** Collapsible quick-view of holdings with live prices, P&L %,
and SVG sparkline charts.

### 7.4 Key Components

| Component                   | File                                                      | Purpose                                              |
| --------------------------- | --------------------------------------------------------- | ---------------------------------------------------- |
| **App**                     | [App.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/App.tsx) | Root shell, chat streaming, state management |
| **PortfolioZone**           | [PortfolioZone.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/PortfolioZone.tsx) | Full portfolio dashboard with valued holdings |
| **StockSearch**             | [StockSearch.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/components/StockSearch.tsx) | Premium stock search autocomplete with chat redirection |
| **BriefingZone**            | [BriefingZone.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/BriefingZone.tsx) | Morning briefing: climate strip, action desk, news |
| **ResearchLayout**          | [ResearchLayout.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/ResearchLayout.tsx) | Research run viewer with DAG graph |
| **OrchestrationGraph**      | [OrchestrationGraph.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/components/OrchestrationGraph.tsx) | React Flow DAG of research pipeline execution |
| **RunHistorySidebar**       | [RunHistorySidebar.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/components/RunHistorySidebar.tsx) | Past research run list |
| **NodeDetailsPanel**        | [NodeDetailsPanel.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/components/NodeDetailsPanel.tsx) | Execution logs for a selected graph node |
| **EvidenceDrawer**          | [EvidenceDrawer.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/components/EvidenceDrawer.tsx) | Included/discarded evidence viewer |
| **ScheduleModal**           | [ScheduleModal.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/ScheduleModal.tsx) | Modal UI for setting recurring research schedules with human-readable options and presets |
| **ActiveSchedulesModal**    | [ActiveSchedulesModal.tsx](file:///Users/pranjal/Projects/financial-agent/dev/frontend/src/features/research/ActiveSchedulesModal.tsx) | Modal UI listing all active background schedules with next run time and deletion controls |

### 7.5 Frontend ↔ Backend Communication

| Frontend Action          | Protocol    | Endpoint                         |
| ------------------------ | ----------- | -------------------------------- |
| Send chat message        | SSE stream  | `POST /api/chat`                     |
| Upload tradebook CSV     | REST        | `POST /api/portfolio/upload`         |
| View raw portfolio       | REST        | `GET /api/portfolio`                 |
| View valued portfolio    | REST        | `GET /api/portfolio/valued`          |
| Refresh live quotes      | REST        | `GET /api/portfolio/quotes`          |
| Trigger deep research    | REST        | `POST /api/research/trigger`         |
| Poll research status     | REST        | `GET /api/research/status/{run_id}`  |
| Search stocks            | REST        | `GET /api/search/stocks`         |
| View research artifact   | REST        | `GET /api/research/artifact/…`       |
| Get recommendations      | REST        | `GET /api/research/recommendations`  |
| Load morning briefing    | REST        | `GET /api/briefing/`                 |
| Resolve ticker           | REST        | `GET /api/tools/resolve-asset`       |
| Get stock quote          | REST        | `GET /api/tools/quote`               |

---

## 8. Data Flow Summary

### 8.1 Chat Flow

```
User types message
  → Frontend POST /api/chat (SSE)
  → main.py builds portfolio context from DB
  → graph.py create_react_agent invoked with portfolio-injected system prompt
  → LLM decides: respond directly or call tools
  → SequentialToolNode executes tools one at a time
  → Tool results fed back to LLM for next round
  → Final response streamed as SSE tokens to frontend
```

### 8.2 Portfolio Upload Flow

```
User uploads CSV
  → POST /api/portfolio/upload
  → portfolio_parser.py: header detection → broker-specific parsing → ticker normalization
  → portfolio_service.py: FIFO lot-matching (buy lots queued, sell lots dequeued)
  → Realized P&L calculated, net positions with weighted avg_cost determined
  → Atomic DB transaction: delete old holdings, insert new import + holdings
  → Response: saved holdings summary
```

### 8.3 Deep Research Flow

```
POST /api/research/trigger → async background task
  → planner: resolve watchlist → tickers + sectors (instruments cache + yfinance fallback)
  → collection: parallel evidence gathering
      - Tavily: macro news, sector news, ticker news
      - ChromaDB: prior research artifacts
      - yfinance: quotes + fundamentals
      - quant: CAGR, Sharpe, max drawdown
      - TA: RSI-14, SMA-50
      - Portfolio: return correlation matrix
  → macro_synthesis: LLM → MacroSynthesis (outlook + drivers + citations)
  → sector_synthesis: parallel LLM per sector → SectorSynthesis
  → ticker_synthesis: parallel LLM per ticker → TickerSynthesis
      (recommendation, confidence, target price, bear case, kill-the-company risk)
  → portfolio_synthesis: CIO LLM → PortfolioSynthesis (allocations, risk aggregates)
  → persist: dual-write to PostgreSQL + ChromaDB
```

### 8.4 Briefing Flow

```
GET /api/briefing/
  → Market status check (NSE hours)
  → Concurrent fetch: Nifty 50, India VIX, holdings breadth, net P&L
  → Latest research artifacts → action cards (high confidence or shifted recs)
  → Top 5 deduplicated news items from evidence packs
  → BriefingResponse assembled and returned
```

---

## 9. Testing

Tests live in [backend/tests/](file:///Users/pranjal/Projects/financial-agent/dev/backend/tests/) and run via `pytest` with `asyncio_mode = "auto"`.

| Test File                     | Coverage Area                        |
| ----------------------------- | ------------------------------------ |
| `test_chat_endpoint.py`       | SSE chat streaming, event parsing    |
| `test_agent_graph.py`         | LangGraph agent compilation, routing |
| `test_portfolio_endpoints.py` | Portfolio CRUD API endpoints          |
| `test_portfolio_parser.py`    | CSV parsing, ticker normalization    |
| `test_briefing.py`            | Briefing service                     |
| `test_deep_research.py`       | Research pipeline                    |

---

## 10. Key Dependencies

### Backend (Python 3.11+)

| Package                 | Purpose                             |
| ----------------------- | ----------------------------------- |
| `fastapi[standard]`     | Web framework + Uvicorn             |
| `langgraph`             | Agent graph orchestration           |
| `langchain` / `langchain-core` | Tool and model abstractions  |
| `langchain-groq`        | Groq Cloud LLM provider            |
| `langchain-ollama`      | Local Ollama LLM provider           |
| `langchain-chroma`      | ChromaDB vector store integration   |
| `sqlalchemy[asyncio]`   | Async ORM                           |
| `asyncpg`               | PostgreSQL async driver             |
| `alembic`               | Database migrations                 |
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
| `vite`                 | Build tool + dev server           |
| `@xyflow/react`        | React Flow graph visualization    |
| `lucide-react`         | Icon library                      |
| `marked`               | Markdown → HTML rendering         |
| `clsx` / `tailwind-merge` | CSS class utilities            |
| `typescript`           | Type safety                       |
