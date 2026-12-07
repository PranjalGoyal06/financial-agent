# Research architecture: evaluation and direction

Status: proposal for review, 2026-12-07. Written against `main` at `d5bc171`, with PR #2 (citation fixes) assumed merged. Companion to `docs/ROADMAP.md` (branch `docs/revamp-roadmap`), which schedules this work as M5 "Research v2".

**Verdict in one line:** keep the deterministic LangGraph pipeline and its evidence-pack contract; widen what a run can be *about* (a question, a few tickers, a theme), make findings structured and diffable, and let chat hand off to research. No rewrite.

---

## 1. Current research architecture

### 1.1 How research starts

| Entry point | Path | Notes |
|---|---|---|
| Research page "Run" button | `frontend/src/features/research/ResearchPage.tsx` → `POST /research/trigger?watchlist_id=` (`backend/app/research/router.py`) | Spawns `_run_research_graph` as an `asyncio.Task` in the web process; registered in `_ACTIVE_TASKS` for cancel. |
| Resume | `POST /research/resume/{run_id}` | Re-invokes the compiled graph with `payload=None` and the same `thread_id`, so LangGraph replays from the last checkpoint (`app/checkpointer.py`). |
| Schedules | `research_schedules` rows created by `POST /research/schedule`; `ScheduleModal.tsx` | `app/research/scheduler.py` mirrors active rows into APScheduler every 60 s and calls the same `_run_research_graph`. |
| Worker | `python -m app.worker` (`backend/app/worker.py`) | Runs the scheduler outside uvicorn (`SCHEDULER_IN_WEB=true` folds it back in). Nothing fires when the laptop, Postgres or the worker is down. |
| Chat | none | Chat never starts research. It reads the latest verdict via `get_ticker_recommendation_tool`; `/recommend` (`app/recommend/`) produces its own separate verdict. |

The only input a run takes is `(user_id, watchlist_id | None)`. `None` means "all holdings plus watchlists" (`app/watchlist/service.get_watchlist`).

### 1.2 How runs are represented

- **`research_runs`**: id, user, watchlist, title, status (`running|completed|failed|cancelled`), `errors` JSONB ("completed with N failed sections").
- **`research_run_events`**: the durable event log (node, target, event_type, level, summary, payload). Written by `ResearchRunLogger` (`app/research/logger.py`) through a single global DB-writer queue, and fanned out to in-process SSE queues. A JSONL file per run holds debug payloads (`/research/logs/{run_id}`).
- **LangGraph checkpoints** (Postgres checkpointer), keyed `thread_id=run_id`, deleted after a run completes.
- **`ResearchState`** (`app/research/state.py`): a TypedDict holding targets (`tickers`, `discovered_tickers`, `sectors`, `ticker_to_sector`), one `EvidencePack` per macro/sector/ticker/portfolio, one typed synthesis per target, `drift_reports`, and `errors`. Dict fields merge through reducers so the per-ticker fan-out can write concurrently.
- **Budget** (`app/research/budget.py`): a per-run cap (default 150 LLM calls, 45 min; `config.py`) carried in a contextvar and charged by a LangChain callback on every model start, so fallbacks and citation repairs count too. Ticker branches that start after exhaustion are skipped and recorded as failed sections.

### 1.3 Node-by-node flow

```mermaid
flowchart TD
    subgraph Start["Initiation"]
        UI["Research page<br/>POST /research/trigger"] --> RUN
        SCH["research_schedules<br/>APScheduler in app.worker"] --> RUN
        RUN["_run_research_graph<br/>budget + checkpointer"]
    end
    RUN --> P1["plan_macro_sector<br/>watchlist → tickers, sectors"]
    P1 --> C1["collect_macro_sector<br/>LLM query gen + Tavily"]
    C1 --> MS["macro_synthesis<br/>LLM + enforce_citations"]
    MS --> SS["sector_synthesis<br/>LLM per sector + enforce_citations"]
    SS --> DS["discover_screen<br/>Nifty 500 movers + spillover LLM + grading LLM"]
    DS --> P2["plan_tickers<br/>merge discovered tickers"]
    P2 -- "Send per ticker" --> RT
    subgraph RT["research_ticker (parallel, max_concurrency=2)"]
        R1["collect r1: LLM queries, Tavily,<br/>quote, 1y bars, fundamentals, quant metrics"] --> TR["triage: sufficiency score<br/>→ follow-up queries if thin"]
        TR --> R2["collect r2 (optional)"]
        R2 --> D["draft → critique → revise<br/>(research_analysis)"]
        D --> CIO["CIO delta (research_cio)"]
        CIO --> V["enforce_citations<br/>invalid → insufficient_data"]
    end
    RT --> REC["reconcile_with_prior<br/>Chroma top-1 prior + drift LLM"]
    REC --> PS["portfolio_synthesis<br/>correlation matrix + LLM"]
    PS --> PER["persist"]
    PER --> ART[("artifacts<br/>source_type=research")]
    PER --> RL[("recommendation_log")]
    PER --> CH[("Chroma")]
    ART --> BR["Briefing / Home action desk"]
    ART --> CHAT["Chat: get_ticker_recommendation_tool,<br/>/recommend prior stance"]
```

Step by step (`app/research/graph.py`):

1. **`plan_macro_sector`** (`nodes/planner.py`, no LLM): loads the watchlist, resolves name and sector from `instruments` or a cached profile, groups tickers by sector.
2. **`collect_macro_sector`** (`nodes/collection.py`): one `research_light` call per target to write up to 3 search queries, then Tavily (`app/search/client.py`, 20-minute cache in `market_snapshots`). Produces the macro pack and one pack per sector.
3. **`macro_synthesis`**, **`sector_synthesis`** (`nodes/synthesis.py`): one structured `research_analysis` call each, then `enforce_citations`. Run before discovery because spillover reads their text.
4. **`discover_screen`** (`nodes/discovery.py`): a yfinance batch download over the Nifty 500 CSV keeps >3% one-day movers (top 5); an LLM extracts "spillover" tickers from macro/sector prose; an LLM grades every candidate 1-10 and promotes scores ≥ 7 (max 5).
5. **`plan_tickers`**: appends discovered tickers. Their sectors are deliberately not collected, so they get a `DEGRADED_MACRO_ONLY` context.
6. **`research_ticker`** (`nodes/ticker.py`, fan-out with `Send`): round-1 collection (LLM-written queries, Tavily, quote, 1y bars, fundamentals, and each quant metric as its own citable `computed_metric` item); deterministic sufficiency gate (`evidence/lib.compute_evidence_sufficiency_score`) with up to 3 LLM follow-up queries when thin (`nodes/triage.py`); then draft → adversarial critique → revise → CIO delta (`CioDelta` may change only recommendation, confidence, target price) → citation enforcement. Unresolvable citations withdraw the call to `insufficient_data`.
7. **`reconcile_with_prior`** (`nodes/reconciliation.py`): per ticker, the top-1 Chroma hit for that target plus one LLM call writes a markdown "drift report".
8. **`portfolio_synthesis`**: computes a 90-day correlation matrix, builds a small portfolio pack (correlation, two macro lines, drift reports), runs one `research_cio` call. With PR #2 its citations are checked against the merged pack of the whole run. On failure it writes a canned fallback summary.
9. **`persist`** (`nodes/persist.py`): one transaction writes macro, sector, ticker and portfolio `artifacts` rows (markdown + serialized evidence pack in `metadata_json`, recommendation/confidence denormalized), indexes them in Chroma (`app/research/store.py`), and appends one `recommendation_log` row per ticker with the price at that moment (`app/research/track_record.py`).

**LLM cost of one run.** For 8 holdings in 4 sectors with 3 promoted discoveries out of ~10 candidates: query generation 5, macro/sector synthesis 5, spillover + grading ~11, per ticker 5-6 × 11 = 55-66, drift ≤ 11, portfolio 1, citation repairs 0-10. **About 90-110 calls.** The 150-call default budget exists because of this.

### 1.4 Evidence and citations

- **One schema everywhere**: `EvidenceItem {id, type, source, url, title, published_at, fetched_at, freshness, summary}` in an `EvidencePack` per target (`app/evidence/schemas.py`). News ids derive from URLs (`search/client._item_id`); metric ids are deterministic (`comp_<ticker>_<metric>`); market items `mkt_quote_*`, `mkt_fund_*`.
- **The LLM sees only `[id] summary` lines** and must cite ids inline. Numbers come from Python (`quant.lib.compute_all_metrics`), never from the model (Principle 1, 12).
- **Blocking enforcement** (`app/research/citations.py`): extract citations (PR #2 adds grouped `[a, b]` and `【a】`), check membership in the pack, give the model one repair attempt with valid ids listed, then discard the section (macro/sector) or withdraw the verdict (ticker). Each check logs a compliance audit event (`evidence/lib.log_compliance_event`).
- **Prior research is intentionally not evidence** for ticker synthesis (comment in `_collect_ticker_r1`): a run must not cite its own earlier conclusions.

### 1.5 Outputs

| Output | Written by | Read by |
|---|---|---|
| `artifacts` rows, `source_type="research"`, `source_ref_id=run_id` | `persist` via `save_research_artifact` | Research `ReportDrawer`, `GET /research/artifact/...`, Library, briefing, `get_ticker_recommendation` |
| `recommendation_log` (verdict, confidence, target price, price, date; no FK so deleting a run keeps history) | `persist` | Track record scorer (in flight on `feat/track-record`) |
| Chroma collection (same artifacts, default embedding) | `save_artifact` | `reconcile_with_prior`, chat/library search |
| `research_run_events` | every node | `RunView` via SSE `/research/stream/{id}` with backlog replay, polling fallback `/research/events` |

### 1.6 Interaction with chat (reactive) and briefing (proactive)

- **Chat** (`app/chat/agent.py`) is a `create_react_agent` over `AGENT_TOOLS` (market data, `web_search_tool`, `compute_metrics_tool`, recommendation and watchlist tools). It shares the data providers and the Tavily client with research but none of its guarantees: web results are returned as JSON to the model and there is no citation check on the answer. Slash commands (`app/chat/commands.py`) route to three small graphs: `/compare`, `/create-artifact`, `/recommend`.
- **`/recommend`** (`app/recommend/nodes.py`) writes a verdict from quote, P/E, margin and the prior research stance. No evidence pack, no citation enforcement, no `recommendation_log` row; it logs an `audit_events` row only.
- **Briefing** (`app/briefing/service.py`) reads the latest research run's ticker artifacts, compares recommendation/confidence with the previous run deterministically, and builds Home's action desk. Its "bear case" snippet is scraped from markdown by looking for a "Bear Case" or "Risks" line.
- **Schedules** are the only proactive mechanism, and they re-run the whole portfolio.

---

## 2. Underlying philosophy

The research design is a direct encoding of `docs/PRINCIPLES.md`, and that is why it should survive:

- **Deterministic graph, not free agents** (`DEEP_RESEARCH.md`, "Governing architectural decision"). No node chooses its own tools. This makes cost bounded and every step auditable (Principles 5, 8).
- **LLM reasons, Python calculates** (1, 12). Metrics, correlation, freshness and sufficiency are computed; graph nodes call providers directly, never through `@tool` wrappers.
- **Evidence ids as the unit of trust** (1, 5, 6). The model can only point at items the system fetched; enforcement is blocking, not advisory.
- **Downside first** (4). `bear_case` and `kill_the_company` precede the recommendation in the schema; a critique pass argues against the draft.
- **Uncertainty and inaction are valid outputs** (3, 7, 10). `insufficient_data` and `no_action` are first-class; a failed citation check downgrades to `insufficient_data` rather than publishing.
- **Accountability over time** (5). `recommendation_log` exists so calls can be scored; the roadmap's differentiator ("an honest ledger") rests on it.

Any change below is judged by whether it keeps these properties under free-tier LLM limits.

---

## 3. Strengths and weaknesses

### Strengths

1. **Evidence contract is right and enforced.** One `EvidencePack` schema, deterministic ids, blocking `enforce_citations` with a single repair (`research/citations.py`). This is stricter than most deep-research products, which attach URLs after the fact.
2. **Modern shape already.** Planner → parallel per-ticker workers (`Send`) → synthesis is the orchestrator-worker pattern, implemented with bounded, typed workers (`nodes/ticker.py`).
3. **Operational maturity.** Checkpointed resume, cancellation, per-run budget charged by callback (`budget.py`), durable event log with SSE replay, partial completion ("completed with N failed sections").
4. **Role-based model routing** (`llm/provider.py`, `config.py` `llm_route_*`): moving a workload to another free provider is config, not code.
5. **Adversarial step and a CIO delta that may only change three fields** (`CioDelta`), which limits how far the strongest model can rewrite cited analysis.
6. **Track-record hook exists**: every verdict is logged with price and date (`track_record.py`).

### Weaknesses

1. **Scope is fixed to "the whole watchlist".** `ResearchState` has no question, no explicit ticker list, no theme; `plan_macro_sector` always reads `get_watchlist`. You cannot research "Is HDFCBANK's NIM compression structural?" or "Which Indian cement names benefit from the capex cycle?".
2. **Too many LLM calls for free tiers.** ~90-110 calls per run (§1.3) versus OpenRouter's 50 free requests/day without credits ([limits](https://openrouter.ai/docs/api-reference/limits)). Every ticker is fully re-synthesised every run even when no new evidence arrived; query generation spends a call per target on what could be templates.
3. **LLM output re-enters as evidence.** `portfolio_synthesis_node` adds drift reports as `type="computed_metric"`, `source="reconciliation_node"`, and macro context lines as `type="prior_artifact"`, `source="internal_computation"`. Those labels claim deterministic provenance for model-written text (Principles 5, 6, 10).
4. **Drift detection is semantic, not structural.** `_reconcile_ticker` takes the top-1 Chroma similarity hit, which is not guaranteed to be the latest run, and asks an LLM to describe differences. Briefing separately diffs recommendation/confidence deterministically (`briefing/service.py`). Two diff mechanisms; the reliable one is the cheap one.
5. **Structured synthesis is thrown away at persist.** Only `analysis_markdown` plus recommendation/confidence are stored (`persist.py`). `bear_case`, `kill_the_company`, `rationale`, `risk_factors`, `target_price` and CIO reasoning survive only in debug logs; briefing scrapes markdown to find a bear case.
6. **Discovery grading has no evidence.** `_grade_candidate` sends only ticker and "reason" (the docstring admits it is mocked without Tavily), so a 1-10 "catalyst score" is model recall, which Principle 1 forbids. Spillover extraction likewise turns prose into tickers without citations.
7. **Target price is an LLM number.** `TickerSynthesis.target_price` and `CioDelta.target_price` are free floats the model invents, then logged to `recommendation_log`. That violates "the LLM reasons, it does not calculate".
8. **Citation enforcement checks membership, not coverage or fidelity.** A section with zero citations passes; `kill_the_company` is excluded from `_ticker_cited_text`; nothing checks that a number in the prose appears in the cited item.
9. **Web-process coupling.** `_ACTIVE_TASKS` and SSE queues are in-memory. A run started by the worker is in another process, so `/research/stream` reports "Run interrupted (process restarted)" for it (`router.stream_run_events`), and `/research/cancel` cannot reach it.
10. **Laptop-only scheduling.** APScheduler with no catch-up: four `CHANGES.md` entries record a 7 AM run that never fired because services were down.
11. **RunView is hard-coded to one pipeline.** `PIPELINE` in `frontend/src/lib/research.ts` lists fixed node ids; any other graph shape would render wrong. The UI shows stages and an event log, not the plan, sources or intermediate findings.

---

## 4. Conflicts with the product direction (ROADMAP.md)

| Roadmap direction | Current architecture | Conflict |
|---|---|---|
| "Ask about anything", ad-hoc research reusing the per-ticker subgraph (P2) | Run = whole watchlist; macro, sector and discovery always run | **Scope.** A one-ticker question pays for macro, all sectors, a Nifty 500 screen and discovery grading. The run input has no place for a question. |
| Stock page with "PAISA's verdict history" and research sections (P1) | Ticker output stored as one markdown blob per run; structured fields lost | **Data shape.** The stock page needs bear case, risks, rationale and verdict history as fields, not scraped text. |
| Inbox: "rarely and with a reason, something changed"; deterministic triggers, LLM only to explain | Drift is an LLM essay each run; no notion of "conclusion changed" | **Change model.** The inbox needs a deterministic "did the conclusion change?" test. Today that only exists inside briefing. |
| Persistent research tasks: schedule + question, diff against last, post only if changed (P2) | `research_schedules` = cron + watchlist only | **Task model.** A schedule has no question, no last conclusion and no output channel other than a new run. |
| Chat as the way you ask; `/research` command returns (Composer v2) | Chat ReAct agent and research graph are separate; `/recommend` is a third, weaker verdict path | **Duplication.** Two verdict generators with different standards; `/recommend` verdicts bypass citations and the track record, which undermines the scored-ledger differentiator. |
| Free LLM providers, at most two threads, background jobs sharing quota | Per-run budget only; no daily ledger across runs, chat and triggers | **Quota.** A scheduled run can drain the day's free quota before chat or the inbox explainer run. |
| Laptop-only unless Q3 says otherwise; "catch up on open" | Missed cron fires are lost; worker runs are invisible to the web process | **Hosting.** Proactive features are unreliable until missed work is caught up and runs are observable across processes. |
| Track record as the differentiator (M2) | Logs LLM target prices and unevidenced discovery calls | **Honesty of the ledger.** Calls should be scored only when they came from cited, enforced research. |

---

## 5. Alternative architectures and workflows

### 5.1 What current deep-research systems do

- **Anthropic Research**: a lead agent plans and spawns 3-5 parallel subagents with separate context windows, each with an explicit objective, output format, tool guidance and boundaries; a separate CitationAgent attaches citations at the end. Multi-agent runs use roughly 15× the tokens of a chat and beat a single agent by 90% on their internal eval; vague delegation caused duplicated work, and early agents preferred SEO content farms until source-quality heuristics were added ([Anthropic engineering](https://www.anthropic.com/engineering/multi-agent-research-system)).
- **OpenAI deep research**: an RL-trained browsing model; the product asks clarifying questions before starting, and the API expects a fully formed prompt, suggesting a rewrite/clarify step upstream ([API guide](https://developers.openai.com/api/docs/guides/deep-research), [launch post](https://openai.com/index/introducing-deep-research/)).
- **Gemini Deep Research**: shows a research plan the user can edit before "Start research"; the API exposes this as collaborative planning (return a plan, refine, approve) and runs in the background ([Gemini Apps help](https://support.google.com/gemini/answer/15719111), [API docs](https://ai.google.dev/gemini-api/docs/deep-research)).
- **Google Finance Deep Search**: query fan-out to many searches, a visible research plan while it works, and a "fully cited" report in minutes ([Google blog](https://blog.google/products/search/new-google-finance-ai-deep-search/)).
- **LangChain open_deep_research**: LangGraph graph of clarify → research brief → supervisor that spawns parallel researcher subgraphs with isolated context and compression → final report; reflection capped by a max-iterations setting ([repo](https://github.com/langchain-ai/open_deep_research), [write-up](https://blog.langchain.com/open-deep-research)).

Common pattern: **clarify → plan (visible, editable) → parallel scoped researchers → compress to findings → write report → cite.** PAISA already has the middle; it lacks the clarify/plan front and the findings layer, and it does citation more strictly than all of them.

### 5.2 Options evaluated

Constraints: free tiers (OpenRouter `:free` 50 req/day without credits, 20 RPM; Gemini free quotas cut sharply in 2025-26 and vary by model ([Gemini limits](https://ai.google.dev/gemini-api/docs/rate-limits)); Groq per-model RPM/RPD limits ([Groq limits](https://console.groq.com/docs/rate-limits)); NVIDIA NIM rate-limited per minute) and zero hallucination.

| Option | Fit with free tiers | Fit with zero-hallucination | Verdict |
|---|---|---|---|
| **A. Status quo pipeline** | Poor: ~100 calls/run, full re-synthesis every time | Good, with the leaks in §3 | Keep as the portfolio path, cut cost |
| **B. Autonomous orchestrator + ReAct subagents** (Anthropic style) | Very poor: unbounded tool loops; ~15× chat tokens | Weak: free-roaming agents fetch and reason in one loop; citations attached post hoc rather than restricted to fetched ids | Reject |
| **C. Plan-and-execute with bounded parallel sub-researchers**: one LLM call writes a typed plan of 2-5 sub-questions; each runs a *fixed* pipeline (ticker subgraph or a topic pipeline) | Good: cost = plan + Σ fixed pipelines, known before running and shown to the user | Good: sub-researchers produce cited findings against their own packs; the plan is a schema, not free text | **Adopt** for question research |
| **D. Iterative gap-fill / verify loop** (open_deep_research reflection) | Acceptable if capped at one extra round | Good if the verifier is deterministic (citation coverage, number matching) and the LLM only proposes gap queries | **Adopt, capped**: generalise the existing triage round; add deterministic verify |
| **E. Persistent research tasks that diff against prior findings** | Good: incremental runs skip unchanged targets; output only when something changed | Good: diff is computed on structured fields, LLM only explains | **Adopt** |
| **F. Research memory** (prior conclusions retrieved into context) | Neutral | Risky if memory becomes citable evidence | **Adopt as context only**: prior findings shown for diffing and "what changed", never citable (keeps the rule in `_collect_ticker_r1`) |
| **G. Hosted deep-research APIs** (Gemini, OpenAI) as the engine | Paid or preview; quotas small | Poor: citations are URLs outside our evidence-id contract; no deterministic metrics | Reject as engine. Possible later as one optional evidence source whose output is re-fetched and re-cited |

---

## 6. Recommended direction

**Evolve.** The graph, evidence contract, budget, checkpoints and event log are sound. Nothing found justifies a rewrite. Five changes:

### 6.1 A run has a scope

Add a typed `ResearchScope` to the run (stored as `research_runs.scope_json`):

```python
class ResearchScope(BaseModel):
    kind: Literal["portfolio", "tickers", "question"]
    watchlist_id: str | None = None      # portfolio
    tickers: list[str] = []              # tickers, or tickers named in a question
    question: str | None = None          # question
    origin: Literal["ui", "schedule", "chat", "task"] = "ui"
```

A router node at `START` picks the path:

- **portfolio**: today's graph, unchanged in shape.
- **tickers**: skip macro collection and discovery; reuse the most recent macro/sector syntheses (≤ 7 days old) as context, else run them for just the needed sectors; fan out `research_ticker`. This is "Research this stock" on the stock page.
- **question**: the plan-and-execute path below.

Extract the per-ticker pipeline into its own module and compiled subgraph (`research/subgraphs/ticker.py`) with an explicit input (`TickerTask` + optional `focus: str`), so all three paths call the same code. `focus` is appended to query generation and the draft prompt ("answer with respect to: ...") without changing the output schema.

### 6.2 Question research: plan → approve → execute → verify

```mermaid
flowchart LR
    Q["question + context chips"] --> PL["plan (1 LLM call)<br/>ResearchPlan: 2-5 sub-questions,<br/>each typed ticker | sector | topic"]
    PL --> AP{"user approves / edits<br/>(LangGraph interrupt)"}
    AP --> FO["Send per sub-question"]
    FO --> TK["ticker subgraph<br/>with focus"]
    FO --> TP["topic pipeline<br/>queries → Tavily → findings"]
    TK --> F[("findings")]
    TP --> F
    F --> GF["gap check (deterministic)<br/>≤1 follow-up round"]
    GF --> AN["answer synthesis<br/>cites merged pack"]
    AN --> VF["verify (deterministic)<br/>membership + coverage + numbers"]
    VF --> PER["persist report + findings"]
```

- **Plan** is a schema, not prose: `ResearchPlan {sub_questions: [{id, text, kind, target, data_needs}], estimated_llm_calls}`. The estimate is computed in Python from kinds (ticker ≈ 6, topic ≈ 3), so the user sees cost before approving. Template sub-questions for common shapes ("compare A vs B", "is X expensive") avoid the plan call entirely.
- **Approval** uses a LangGraph `interrupt` before fan-out. Chat- and UI-started runs wait for approval (Principle 2 for anything that spends quota); scheduled tasks run with their stored plan.
- **Topic pipeline** is the ticker pipeline minus market data: LLM queries → Tavily → pack → one structured `Findings` call (claims, each with ids) → `enforce_citations`. Two to three calls. No ReAct.
- **Verify** extends `evidence/lib`: (a) membership, as today; (b) coverage: every sentence-level claim in findings and answer carries at least one id, else the claim is dropped or labelled inference; (c) number fidelity: every number in cited prose must appear in one of the cited items' summaries, else flagged. All deterministic. Failures downgrade to "insufficient data" for that sub-question, never silently pass.
- **Answer synthesis** cites against the merged pack of the run (the same rule PR #2 introduces for portfolio synthesis) and must state which sub-questions were answered, partially answered, or unanswerable.

### 6.3 Findings are first-class and diffable

New table `research_findings`: `id, run_id, scope_key, target, kind (thesis | risk | bear_case | catalyst | answer), text, evidence_ids JSONB, recommendation, confidence, created_at`. `persist` writes the full `TickerSynthesis` as findings (fixing §3.5); the stock page, briefing and chat read fields, not markdown.

With findings stored, **diff is deterministic**: per `scope_key` (ticker, or a hash of a task's question), compare latest vs previous run: recommendation change, confidence delta ≥ 10, new or dropped risk findings, new evidence ids since last run. This replaces the Chroma drift LLM in `reconcile_with_prior`; one LLM call writes the "what changed" sentence only when the diff is non-empty. Drift text stops being evidence (§3.3).

Findings are also the **research memory**: prior findings for a target are loaded as *context* ("previous view, dated ...") for the draft and for "what changed", never as citable items. Chroma remains for semantic search in chat and library.

**Incremental re-synthesis** falls out of this: if a ticker's new pack has no evidence ids beyond the previous run's and price moved less than a threshold, skip draft/critique/revise/CIO, carry the previous findings forward and mark them "reconfirmed, no new evidence". On a quiet day this cuts a portfolio run from ~100 calls to the ~20 needed for macro, sectors and the tickers that actually had news.

### 6.4 Persistent research tasks feed the inbox

New table `research_tasks`: `id, scope_json, cadence (cron), plan_json (approved), last_run_id, last_digest, is_active, notify_policy`. `research_schedules` becomes a task with `kind="portfolio"` (migrate rows, keep the endpoint as a thin alias until the UI moves).

Each task run: execute scope with the approved plan → findings → diff vs `last_digest` → if changed, write one `insights` row (the roadmap's inbox table) with the diff and the one-sentence explanation, linked to the run; if unchanged, record "no change" and post nothing. A daily cap on inbox items applies across tasks.

Scheduling becomes **catch-up-first**: on worker (and web) start, any active task whose last successful run is older than its most recent cron fire runs once (coalesced). APScheduler's `misfire_grace_time`/`coalesce` handles the running case; the startup sweep handles "laptop was off". Run control moves to the database: a `cancel_requested` column polled between nodes, and the stream endpoint decides liveness from `research_runs.status` plus a heartbeat timestamp instead of `_ACTIVE_TASKS` (fixes §3.9). Hosting the worker (ROADMAP Q3) then changes reliability, not design.

### 6.5 The deep-research UI

`RunView` becomes data-driven: stages come from the run's plan (portfolio runs synthesize a plan from their fixed pipeline), not `PIPELINE`. New event types: `plan_proposed`, `plan_approved`, `evidence_added`, `finding_ready`, `verify_result`.

| Stage | What the user sees | Actions |
|---|---|---|
| **Plan** | Restated question; 2-5 sub-questions with type chips (ticker / sector / topic); estimated LLM calls against today's remaining quota; which prior findings will be compared | Edit, remove or add sub-questions; Approve; Cancel |
| **Sources** | Live list per sub-question: title, domain, published date, freshness badge, and computed items (metrics, quotes) marked as computed. Count of sources dropped for staleness | Open source; exclude a source (re-run that sub-question's synthesis) |
| **Findings** | Cards per sub-question as they complete: claims with citation chips; verify status (verified, inference, withdrawn); bear case and risks shown before any upside | Expand evidence; "dig deeper" on one sub-question (one extra round, budget permitting) |
| **Report** | Answer first, with explicit confidence and "insufficient data" sections; "What changed since <date>" from the diff; citations resolve to the evidence drawer; links to the stock page(s) | Save to Library (with source run link), convert to persistent task, ask a follow-up in chat |

Portfolio runs get the same four panes; their "plan" is the watchlist grouped by sector plus discovery candidates, and the report pane shows the portfolio synthesis with per-ticker cards.

### 6.6 Chat hands off to research

- **Rule**: chat answers anything one or two tool calls can answer with fetched data (quote, metric, a news search). Anything that needs a verdict, multiple sources compared, or more than one target becomes research.
- **`/research <question>`** (Composer v2 token) creates a `question` run with `origin="chat"` and returns a **plan card** in the conversation; approving it starts the run; the card updates to a progress chip and then a report card linking to `RunView`.
- **`propose_research` tool** for the ReAct agent: it may *propose* a plan card when the user's question exceeds the rule above; it cannot start a run (Principles 2, 8).
- **`get_research_findings(target | question)` tool** replaces ad-hoc recommendation lookups: chat quotes stored findings with their dates and evidence ids rather than re-deriving views.
- **`/recommend` becomes a thin front-end to a `tickers` run with one ticker**: if findings for that ticker are under N days old, show them with their date and offer "refresh"; otherwise propose a one-ticker research plan. That removes the second, unevidenced verdict path and puts every verdict into `recommendation_log` through the same enforcement.

### 6.7 Quota and honesty fixes (independent of scope)

- **Daily LLM ledger** (`llm_usage` rows per call: role, provider, run/chat id) with per-provider daily ceilings from config. Research runs check remaining quota before approval and before each ticker; chat and inbox explainers get a reserved slice.
- **Templates over LLM calls** where the output is mechanical: macro/sector/ticker query generation uses templates; LLM query writing only in follow-up rounds and topic research.
- **Provenance**: anything model-written is never an `EvidenceItem`. Remove drift reports and macro context lines from the portfolio pack; the portfolio synthesis cites the merged run pack (PR #2) and receives ticker findings as context.
- **Discovery**: candidates get a real evidence pack (one Tavily query each, existing cache) before grading, and the grade must cite it; spillover tickers must be cited to macro/sector evidence. Otherwise drop the vector.
- **Target price**: remove from the model's schemas; if wanted later, compute it in a Layer 2 tool from explicit, cited assumptions. `recommendation_log.target_price` stays null until then.

---

## 7. Implementation roadmap

Sizes as in ROADMAP.md (S ≈ under half a cycle, M ≈ one cycle, L ≈ two or more). Each step is one reviewable PR into `main` with tests that stub LLMs and network, plus `High_Level_Overview.md`/`CHANGES.md` updates.

| # | Step | Size | Depends on | PR ends with |
|---|---|---|---|---|
| 1 | **Research honesty pass**: persist full `TickerSynthesis` as structured metadata (findings table comes in 4); drop LLM text from evidence packs; remove `target_price` from model schemas; give discovery candidates evidence or drop grading; include `kill_the_company` in citation checks | S | PR #2 merged | Unit tests on pack provenance (no model-written items) and persisted fields |
| 2 | **Run control in the database**: `cancel_requested` + heartbeat on `research_runs`; stream/cancel work for worker-started runs; startup catch-up for missed schedules | S | – | Test: run started in a second process streams and cancels; missed-fire sweep test |
| 3 | **Quota ledger + template queries**: `llm_usage` table, per-provider daily ceilings, pre-run quota check, templated round-1 queries | M | Free cloud providers (ROADMAP P0) | Measured calls per run before/after on a fixture watchlist |
| 4 | **Findings + deterministic diff**: `research_findings`, diff service, replace Chroma drift LLM with diff + one explainer call; briefing reads the diff service instead of its own comparison | M | 1 | Diff tests on fixture runs; briefing parity test |
| 5 | **Incremental re-synthesis**: skip unchanged tickers (no new evidence ids, small price move); "reconfirmed" findings | S | 4 | Quiet-day fixture run uses ≤ 25% of baseline calls |
| 6 | **Scoped runs**: `ResearchScope`, `scope_json`, router node, ticker subgraph extracted with `focus`; `tickers` path; `POST /research/runs` with scope (keep `/trigger` as alias) | M | 1 | Portfolio graph output unchanged on fixtures; one-ticker run test; regenerated API types |
| 7 | **Question research backend**: `ResearchPlan` schema + plan node + `interrupt` approval + topic pipeline + answer synthesis + deterministic verify (coverage, number fidelity) + eval cases in `app/evals` | L | 3, 4, 6 | Eval run on 10 fixed questions: 0 unresolved citations, coverage report |
| 8 | **Deep-research UI**: data-driven `RunView` (plan, sources, findings, report panes), plan editing/approval, citation chips to evidence drawer. Mock as an artifact first per ROADMAP §6 | M | 7; design pass (M3) | Mock sign-off, then PR with component tests |
| 9 | **Chat hand-off**: `/research` command token and plan card, `propose_research` and `get_research_findings` tools, `/recommend` routed to one-ticker research | S | 6, 7, 8; Composer v2 | Chat tests: agent proposes but cannot start; `/recommend` writes `recommendation_log` via research |
| 10 | **Persistent research tasks**: `research_tasks` (migrate schedules), stored approved plan, diff → `insights` when changed, daily cap; "Convert to task" from the report pane | M | 4, 7; inbox (ROADMAP M4) | Task run with no change posts nothing; changed conclusion posts one insight |

Ordering notes:

- **1 and 2 can land now**, alongside M1/M2; they are small and make the track record honest before scoring starts.
- **3 → 4 → 5** is the cost track; it pays off for the existing portfolio runs before any new feature ships.
- **6 → 7 → 8 → 9** is the capability track and matches ROADMAP M5. Step 7 is the only L; split it at the `interrupt` boundary if it runs long (plan + approval first, execution second).
- **10 waits for the inbox**; until then, tasks can be created but post nothing except run history.
- Migrations: steps 2, 3, 4, 6 and 10 each add one; per ROADMAP §6 only one migration PR may be open at a time, so the two tracks must serialise there.
