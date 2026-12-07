# PAISA roadmap (v2 planning)

Status: draft for Pranjal's review, 2026-12-07. Built from the "Project Revamp" brain dump, an audit of `main` at `d5bc171`, and light external research. Nothing here is a commitment until the open questions at the bottom are answered.

The short version: most of what the brain dump asks for already exists in some form after the summer revamp. The app does not need another rewrite. It needs (1) a few foundations that unblock everything else, (2) a better chat and library, (3) a proper per-stock workspace with a quiet proactive layer, and (4) two genuinely differentiating features: a scored recommendation track record and historical stress testing. US equities come after that, as a foundation change rather than a bolt-on.

---

## 1. Where the app actually is today

| Area in the brain dump | What already exists on `main` | Real gap |
|---|---|---|
| A.1 Composer | Slash commands (`/compare`, `/recommend`, `/create-artifact`), `@`/`$` mentions with a suggestion menu, model picker (`frontend/src/features/chat/Composer.tsx`, `mentions.ts`) | Commands are plain text, not tokens. No `/research`. No context chips (which stock, which portfolio the agent is looking at). |
| A.2 Analysis modes | One ReAct agent with market data, web search, `compute_metrics_tool` (quant + TA), watchlist and recommendation tools (`backend/app/chat/tools.py`) | No notion of an analysis "lens"; the agent decides everything implicitly. |
| A.3 Conversations | Sessions with list, get, rename (PATCH) and delete; history replay incl. cards | Every session is "New Chat". No search, pin or archive. |
| A.4 Library | `artifacts` table with title, markdown, tags, ticker, metadata; Library page; Chroma indexing | No save-from-any-message, no folders/collections, no versions, no link back to the source message. |
| B Workspace | Mantine AppShell with Home (briefing + holdings sidebar), Portfolio, Chat, Research, Library, Settings | No per-stock page. Dense tables and charts are minimal (one Sparkline component). No command palette. |
| B.4 "Alive" | Briefing on Home; cron research schedules run by `python -m app.worker` | Nothing runs unless the laptop, Postgres and the worker are up. CHANGES.md has four separate "7 AM run didn't fire because everything was offline" entries. There is no insights feed or notification model. |
| C Research | LangGraph pipeline: macro → sector → screen → per-ticker fan-out (collect → triage → follow-up → synthesis) → reconcile with prior → portfolio synthesis → persist. Checkpointed, resumable, budgeted, streamed to a RunView | Research is one big "run the whole portfolio" job. You can't ask it one question about one company or a theme. Grouped/portfolio citations are being fixed in PR #2. |
| 4.2 Track record / virtual portfolios | `recommendation_log` records every verdict with date and price | Nothing scores it yet. |
| 4.1 US stocks | yfinance can quote US tickers | `exchange_from_ticker` returns only NSE/BSE, currency defaults to INR, screener is the Nifty 500 CSV, tradebook parser is Zerodha/Groww only. |

Docs debt found on the way: `docs/High_Level_Overview.md` still describes the pre-revamp `dev/` layout (`graph.py`, Groq/Ollama only). `docs/CHANGES.md` has no revamp entries. `REVAMP.md`, `SPRINT_PLAN.md`, `FIGMA.md` and the `DEEP_RESEARCH*` docs are historical. These get cleaned up in M1 so new threads don't read stale architecture.

## 2. Things in the brain dump I'd push back on

- **"AI-first trading-suggestion platform."** The project's own principles (PRINCIPLES.md 4, 7, 9) and topic are about investing decisions with evidence and a bias against needless activity. "Trading suggestions" reads like short-term signals, which would pull the product toward exactly the high-turnover behaviour those principles forbid. I suspect this phrase came from the AI rewrite. See question 1.
- **Separate `/technical-analysis`, `/fundamental-analysis`, `/quantitative-analysis` commands.** Power users don't think in modes; they ask "is RELIANCE expensive?" and expect the right tools. Recommendation: the agent infers intent by default, and the composer offers optional **lens chips** (Fundamentals, Technicals, Risk, Valuation, News) that constrain tools and the answer template when the user wants control. Slash commands stay for *actions that produce an object*: `/research`, `/compare`, `/stress-test`, `/save`. Lenses describe *how to think*; commands describe *what to make*.
- **Customizable drag-and-drop dashboards and configurable layouts (B.3).** Large effort, low value for one user. A fixed, well-designed layout plus a command palette (Cmd-K) and keyboard shortcuts gets 90% of the power-user feel. Not worth it.
- **"Continuously monitoring" agents.** On free LLM tiers (OpenRouter `:free` is about 50 requests/day; NVIDIA's free endpoint is rate-limited per minute) an always-thinking agent will burn the quota by mid-morning, and on a laptop it isn't running anyway. Recommendation: **deterministic triggers, LLM only to explain**. Cheap rules (price move > 2σ, volume spike, new filing/news for a held stock, recommendation now stale, earnings date within 7 days) run on a schedule with zero LLM calls; only a fired trigger costs one call to write the "why this matters" line.
- **A full multi-agent research rewrite.** The current graph is already a planner + parallel per-ticker workers + synthesis, with checkpoints and budgets. That's the modern shape. What's missing is *scope* (ask about anything, not only the whole portfolio) and *continuity* (research that updates itself). Evolve it; don't replace it.
- **Financial knowledge graph, macro dashboards, strategy backtesting.** Parked (P3). Backtesting rules-based strategies drifts toward a trading tool; stress-testing a portfolio against history gives most of the insight with a fraction of the scope.
- **Eight separate planning documents (Phase 3 of the dump).** Too much paper for a low-priority project. This roadmap plus one research-architecture doc and a short decisions log are enough.
- **"Could become a product."** Fine to keep code clean, but don't add multi-user auth yet. Note that in India, publishing buy/sell recommendations to other people is regulated (SEBI Research Analyst / Investment Adviser rules), so a public version would need a different posture than a personal tool. See question 4.

## 3. Product direction in one paragraph

PAISA is a personal research desk that keeps an honest ledger. Every stock has a page that gathers its data, the research done on it, the conversations about it and how PAISA's past calls on it turned out. Chat is how you ask; the library is where answers you want to keep live; the inbox is where PAISA tells you, rarely and with a reason, that something changed. The differentiator against Google Finance's Deep Search is not more AI, it is accountability: citations that resolve, calls that are scored against the market, and portfolios stress-tested against history.

## 4. Prioritized backlog

Complexity: S ≈ under half a cycle, M ≈ one cycle, L ≈ two or more. A cycle is about five hours of agent work.

### P0: foundations (unblock everything else)

| Feature | Why | Cx | Depends on |
|---|---|---|---|
| Merge PR #2 (citations, splits) | Correctness; later work builds on it | – | Your review |
| Free cloud LLM providers (OpenRouter, NVIDIA NIM) behind existing role routing | Parallel threads and background jobs need more than one quota; already in IDEAS.md | S | New API keys (free) |
| Response models for dict endpoints | Generated TS client covers everything; parallel frontend and backend work stops conflicting on hand-written `types.ts` | M | – |
| Docs reset: rewrite High_Level_Overview for the current tree, archive old plans, start `docs/DECISIONS.md` | Every thread reads these first; stale docs cause wrong code | S | – |
| Market dimension on instruments (`market`, `currency`, `exchange` enum incl. US) | Cheap now, a painful migration later; no US features yet | S | Answer to Q2 |

### P1: core experience and differentiators

| Feature | Description | Cx | Depends on |
|---|---|---|---|
| **Track record** | Score `recommendation_log` at 1/3/6 months: hit rate, return vs Nifty, calibration of confidence scores. Show on Research page and on each stock page. Doubles as the "AI virtual portfolio". | M | – |
| **Conversation management** | Auto-title from first exchange (one cheap call), search, pin, archive; sidebar grouped by date | S | Free LLM provider |
| **Composer v2** | Commands and mentions as tokens (Mantine's TipTap integration), lens chips, context chips (current stock/portfolio), `/research` back | M | – |
| **Library v2** | "Save" on any assistant message or research section; collections; full-text search; link to source message/run; simple version history (new row per edit) | M | Response models |
| **Stock page** | `/stock/:symbol`: price chart (lightweight-charts), key fundamentals, PAISA's verdict history and track record, research sections, related chats and library items, "Ask about this" | L | Track record |
| **Design system pass** | Dense tables, number formatting, tabular figures, up/down colours, chart theme, Cmd-K palette, keyboard nav. Mock it first as a published artifact for your sign-off. | M | – |
| **Inbox (proactive layer v1)** | `insights` table; deterministic triggers run by the worker; one LLM call per fired trigger to explain; badge + Home section; daily cap | M | Q3 (hosting) |
| **Stress test** | Pick portfolio/watchlist/manual list; replay historical windows (2008, 2013 taper, 2016 demonetisation, 2020 Covid, 2022 rate hikes, plus custom range); drawdown, recovery time, contribution by holding, concentration; LLM writes the explanation from computed numbers only. A dedicated page, also callable as `/stress-test`. | L | – |

### P2: useful enhancements

| Feature | Cx | Note |
|---|---|---|
| Ad-hoc research ("research a question") reusing the per-ticker subgraph, with a live plan/sources view | L | Designed in the research doc (M1), built in M4 |
| Persistent research tasks: a schedule + a question; each run diffs against the last and posts to the inbox only if the conclusion changed | M | Builds on schedules and the inbox |
| Watchlist intelligence: daily summary, unusual movers, ranking by triggers fired | S | Falls out of the inbox |
| Virtual portfolios (user-made paper portfolios) | M | Only if the track record doesn't already satisfy the need |
| US equities: SEC EDGAR fundamentals (free, keyless), yfinance quotes, USD/INR conversion, NYSE/NASDAQ calendars, S&P 500 screener list | L | After Q2 |
| Pre-tradebook opening balances, capital-gains tax view (STCG/LTCG) | M | From earlier brainstorm |
| Earnings and corporate-event calendar per holding | S | Feeds the inbox |

### P3: exploratory or not worth it now

Customizable dashboards, knowledge graph, rules-based strategy backtesting, macro dashboard, multi-user auth, mobile layout beyond "doesn't break", prediction-market data.

## 5. Schedule

Assumes about two ~5-hour cycles a week and at most two threads in flight. Each milestone ends with PRs into `main` that you review and merge; nothing reaches `main` without your approval.

| Milestone | Cycles | Threads in parallel | Output |
|---|---|---|---|
| **M0. Decide** (now) | – | – | You answer the questions below; this doc is updated |
| **M1. Foundations** | 2 | A: providers + response models + market column. B: docs reset + research architecture doc (writing only) | 2–3 PRs, `docs/RESEARCH_ARCHITECTURE.md` |
| **M2. Ledger and chat** | 2 | A: track record. B: conversation management + composer v2 | 2 PRs |
| **M3. Workspace** | 2–3 | A: design system mock (artifact) → design pass. Then stock page + library v2 | 2–3 PRs |
| **M4. Alive** | 2 | A: inbox + triggers. B: stress test | 2 PRs |
| **M5. Research v2** | 2–3 | Single thread: ad-hoc research + persistent tasks, per the M1 doc | 1–2 PRs |
| **M6. Multi-market** | 2–3 | Single thread: US data, currency, portfolio support | 1–2 PRs |

Roughly 6–8 weeks at that pace. Anything can be reordered; M2 (track record) is the one I'd protect, because every later feature gets more honest with it.

## 6. How the work runs with Claude

- **Project chat = steering.** You drop ideas there; the coordinator files them into `docs/IDEAS.md` or this roadmap and opens a thread per workstream when a milestone starts.
- **One thread per workstream, at most two at once.** More would hit the free LLM limits during testing and the shared-file conflicts below. Each thread works in its own sibling worktree under `~/Projects/financial-agent/`, on a branch off `origin/main` named `feat/<stream>-<slug>` (or `fix/`, `docs/`), and ends in a PR. The local `dev` worktree is never pulled into.
- **Shared files have owners.** Conflict hotspots and the rule for each:
  - Alembic migrations: only one open PR may add a migration at a time; the second rebases and re-points `down_revision`.
  - `frontend/src/api/schema.d.ts`: never hand-merged; regenerate with `npm run gen:api` after rebasing.
  - `AppLayout.tsx` / routes and `models.py`: the milestone's "A" thread owns them; "B" asks via the coordinator.
- **Shared docs in the repo are the contract between threads.** Every thread reads `docs/ROADMAP.md`, `docs/DECISIONS.md` (one-paragraph ADRs: decision, why, date) and `docs/PRINCIPLES.md` before starting, and updates `High_Level_Overview.md` and `CHANGES.md` per AGENTS.md before opening its PR.
- **Artifacts for anything visual.** UI changes start as a published mock you can click through; code starts after you OK it. Saves a cycle of building the wrong thing.
- **Subagents only where they pay**: a review pass (`/code-review`) before each PR, and a research subagent for the research-architecture doc. Not for routine coding.
- **Scheduled tasks**: limited use while everything lives on the laptop. Two worth having: a weekly local job that runs the eval harness and the track-record scorer and posts the numbers, and (if you host the worker) the trigger scan. Cloud scheduled tasks can't reach your local Postgres.
- **Cadence**: each thread works in ~5-hour cycles, stops at a clean commit, and notes in its PR where it stopped.

## 7. Decisions so far (2026-12-07)

1. **Long-term investing calls**, not short-term trade ideas. TA stays a supporting lens; no intraday data or trade-signal alerts.
2. **US stocks**: build multi-market research and watchlists first (tiers 1–2 below); holding US stocks in the portfolio (tier 3) only if Pranjal actually holds them.
3. **Always-on**: the worker and Postgres will run on Pranjal's homelab. Packaging it as Docker images + compose is also the first step toward a distributable build.
4. **Personal tool for now, distributable later**: keep `user_id` scoping and config-driven setup; no auth or SEBI-facing work until distribution is real.
5. **Pace**: no fixed cadence. Work runs continuously in waves of up to three parallel workstreams, limited only by usage limits.

### US equities: depth tiers

| Tier | What it covers | Effort |
|---|---|---|
| 1. Research coverage | `market`/`currency`/`exchange` on instruments; resolver accepts `AAPL` and `RELIANCE.NS`; yfinance quotes and history; SEC EDGAR company facts for fundamentals; per-market benchmark (S&P 500 vs Nifty 50) in research and track record; S&P 500 screener list | ~1.5 cycles |
| 2. Cross-market watchlists | Mixed watchlists, USD/INR history (`USDINR=X`), INR-normalized comparison, both markets' hours and holidays in the briefing | ~0.5 cycle |
| 3. Holdings | US broker CSV import (each broker differs), USD cost basis with FX at trade date, INR return split into stock return and rupee move, dividends net of US withholding, Indian tax treatment of foreign shares | ~2 cycles |

## 8. Execution waves

- **Wave 1 (running)**: track record; typed API responses + docs reset; research architecture doc.
- **Wave 2**: conversation management + composer v2; US tiers 1–2; homelab packaging (Dockerfiles, compose with worker, health checks).
- **Wave 3**: inbox with deterministic triggers; stress test; design-system pass + stock page.
- **Wave 4**: research v2 per `docs/RESEARCH_ARCHITECTURE.md`; free LLM providers once keys exist; library v2.

Sources for the external facts above: [Google Finance Deep Search announcement](https://blog.google/products/search/new-google-finance-ai-deep-search/), [Google Finance June 2026 update](https://blog.google/products-and-platforms/products/search/google-finance-updates-june-2026/), [OpenRouter on free LLM API limits](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/), [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).
