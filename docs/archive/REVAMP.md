# Revamp tracker

This is the working list for the revamp on the `revamp` branch. Pranjal's budget is at most four work cycles, each about five hours apart. Cycle 1 covers Phases 0 and 1, cycle 2 covers Phase 2, cycle 3 covers Phase 3, and cycle 4 covers Phase 4 plus the Phase 5 basics, followed by a final end-to-end test and a notification. Only work in this plan gets done; new ideas go in docs/IDEAS.md. Each milestone is tested end to end against cloud LLMs only, with no local inference. A step counts as done only when its tests pass and the commit is pushed.

The plan and its rationale are in the review doc: https://claude.ai/artifact/PQJ5ow85QsjS2YX39pDwqJ

## Phase 0: secure the git state
- [x] 0. Commit the CHANGES.md diagnostics. Create and push the `revamp` branch, push `backup/reactive-reasoning`, and push the `archive/*` tags. PR #1 and `origin/dev` are left untouched.

## Phase 1: make it boot and testable
- [x] 1a. Add apscheduler and pin chromadb. Create the Chroma client lazily. Fix `.gitignore` and add `.env.example`. Remove the API key from `/api/health`. Sanitize rendered markdown with DOMPurify.
- [x] 1b. Give the tests an isolated database so they stop wiping `market_snapshots`. Add a CI workflow that runs ruff and pytest.
- [x] 1c. Adopt Alembic with a baseline migration and remove the ad-hoc ALTER in `init_db`.
- [x] 1d. Write unit tests for quant/lib, ta/lib and FIFO (sells, oversells, splits), checked against hand-computed values.

## Phase 2: fix the silent wrong answers
- [x] 2.0. Upgrade to LangChain 1.x and langchain-google-genai 3.x. Gemini 3 tool calls fail with a missing `thought_signature` error on 2.1.12, which breaks chat on the default model. Found in the cycle 1 end-to-end test.
- [x] 2a. Fix the correlation input, the triage inversion, spillover ordering (or delete spillover), the /recommend quote keys, the fallback top_picks and the precedence bugs. Add a regression test for each.
- [x] 2b. Make the Gemini pacing opt-in and limit it to research. Scope the circuit breaker to a single run.
- [x] 2c. Make citation validation blocking, and put the full metrics into the evidence as separate citable items.
- [x] 2d. Replace the swallowed node errors with recorded node errors that show up in the run status.

## Phase 3: architectural revamp
- [x] 3a. Introduce a canonical instrument identity with one resolver, and migrate holdings, watchlists and artifacts to it. *Yahoo symbol is the key; FKs from holdings, watchlist items and ticker artifacts; `instruments/resolver.py` is the one resolver; migration `b7d1c0de0004`.*
- [x] 3b. Build a layered skeleton (api/v1 routers, services, repositories) and move portfolio, watchlists and briefing onto it. *Routers stay with their feature (router → service → repository); `app/api` mounts them once at `/api/v1`, with `/api` kept as a legacy alias until Phase 4. `main.py` is now just the app factory.*
- [x] 3c. Add one MarketDataService that owns caching and rate limits, and route all tools and nodes through it. *`app/market_data/service.py`: memory + Postgres cache, shared in-flight calls, concurrency limit and pacing. The eight quant/TA tools are now one `compute_metrics_tool`.*
- [x] 3d. Keep a single chat router and a single chat history. Move prompts into files. *`app/chat/commands.py` is the only slash-command router; `chat_messages` is the only history (the chat no longer uses the LangGraph checkpointer), and command cards are stored in `blocks_json`. Prompts live in `app/prompts/**/*.md`.*
- [x] 3e. Make model routing config-driven, mapping each role to a provider and model. *`LLM_ROUTE_*` settings drive `structured_for_role`/`model_for_role`; `GET /api/v1/models` serves the provider and model catalog (default model plus `LLM_MODELS_<PROVIDER>`). The frontend switches to it in Phase 4.*
- [x] 3f. Restructure the research graph: per-ticker fan-out with Send, a checkpointer, a budget, and a delta schema for the CIO step. Take prior research out of the evidence. *`research_ticker` runs collect → triage → follow-up → synthesis per ticker in parallel; runs checkpoint to Postgres under `thread_id=run_id` and `POST /api/v1/research/resume/{run_id}` continues a failed run; `RESEARCH_MAX_LLM_CALLS` / `RESEARCH_MAX_MINUTES` cap each run; the CIO returns `CioDelta`; Chroma priors only feed the drift step.*
- [x] 3g. Move scheduling and background runs out of the web process. *`python -m app.worker` mirrors `research_schedules` into APScheduler and runs them; `python -m app.cli research|resume|schedules` for cron and one-offs. `SCHEDULER_IN_WEB=true` keeps the old single-process mode. Manual runs from the UI still run in the web process so they can stream.*
- [x] 3h. Delete dead code and debris. *Unused functions and stub nodes, stray scripts, `experiments/`, the old sample CSV and the `SamsungPractice` gitlink (untracked, left on disk); E402 cleaned up; `seed_instruments.py` now seeds from the bundled Nifty 500 list.*

## Phase 4: frontend on a component library (Mantine by default, unless Pranjal picks otherwise)
- [x] 4a. Add a typed API client generated from OpenAPI, TanStack Query and one SSE hook. *openapi-typescript + openapi-fetch (`npm run gen:api`, checked in CI by `check:api`); query hooks in `src/api/queries.ts`; `useSse` is the only SSE reader, used by chat and research.*
- [x] 4b. Add the library, an AppShell and per-zone routes. *Mantine 9 with lazy routes for Home, Portfolio, Chat, Research, Library and Settings; the legacy `/api` mount is removed.*
- [x] 4c. Port Chat and Research. *Chat keeps slash commands, `$`/`@` mentions, tool-call groups, cards and history replay. Research shows the pipeline, a per-ticker table, reports, warnings, stop/resume and schedules.*
- [x] 4d. Port Portfolio, Briefing, Watchlists, Library and Settings, and delete the old CSS. *The old `src/`, its hand-written CSS and the xyflow graph are deleted.*
- [x] 4e. Add ESLint, Prettier and Vitest, plus a frontend CI job. *CI runs lint, format check, tests, `check:api` and the build.*

## Phase 5: treat it as an ML system (basics in cycle 4)
- [x] 5a. Log every recommendation with its date and price so it can be scored later. *`recommendation_log` table (migration `c5e8a1f00005`), written by the persist node; a missing quote logs a null price instead of failing the run.*
- [x] 5b. Build a small eval harness over cached evidence: citation precision, schema validity, and run-to-run agreement. *`python -m app.evals.harness [--runs N] [--json]` reads stored artifacts and their evidence packs; no LLM calls.*
