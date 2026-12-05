# Revamp tracker

This is the working list for the revamp on the `revamp` branch. Each step is sized to fit one scheduled work session, which runs about every five hours. A step counts as done only when its tests pass and the commit is pushed. Mark a step `[x]` in the same commit that finishes it.

The plan and its rationale are in the review doc: https://claude.ai/artifact/PQJ5ow85QsjS2YX39pDwqJ

## Phase 0: secure the git state
- [x] 0. Commit the CHANGES.md diagnostics. Create and push the `revamp` branch, push `backup/reactive-reasoning`, and push the `archive/*` tags. PR #1 and `origin/dev` are left untouched.

## Phase 1: make it boot and testable
- [ ] 1a. Add apscheduler and pin chromadb. Create the Chroma client lazily. Fix `.gitignore` and add `.env.example`. Remove the API key from `/api/health`. Sanitize rendered markdown with DOMPurify.
- [ ] 1b. Give the tests an isolated database so they stop wiping `market_snapshots`. Add a CI workflow that runs ruff and pytest.
- [ ] 1c. Adopt Alembic with a baseline migration and remove the ad-hoc ALTER in `init_db`.
- [ ] 1d. Write unit tests for quant/lib, ta/lib and FIFO (sells, oversells, splits), checked against hand-computed values.

## Phase 2: fix the silent wrong answers
- [ ] 2a. Fix the correlation input, the triage inversion, spillover ordering (or delete spillover), the /recommend quote keys, the fallback top_picks and the precedence bugs. Add a regression test for each.
- [ ] 2b. Make the Gemini pacing opt-in and limit it to research. Scope the circuit breaker to a single run.
- [ ] 2c. Make citation validation blocking, and put the full metrics into the evidence as separate citable items.
- [ ] 2d. Replace the swallowed node errors with recorded node errors that show up in the run status.

## Phase 3: architectural revamp
- [ ] 3a. Introduce a canonical instrument identity with one resolver, and migrate holdings, watchlists and artifacts to it.
- [ ] 3b. Build a layered skeleton (api/v1 routers, services, repositories) and move portfolio, watchlists and briefing onto it.
- [ ] 3c. Add one MarketDataService that owns caching and rate limits, and route all tools and nodes through it.
- [ ] 3d. Keep a single chat router and a single chat history. Move prompts into files.
- [ ] 3e. Make model routing config-driven, mapping each role to a provider and model.
- [ ] 3f. Restructure the research graph: per-ticker fan-out with Send, a checkpointer, a budget, and a delta schema for the CIO step. Take prior research out of the evidence.
- [ ] 3g. Move scheduling and background runs out of the web process.
- [ ] 3h. Delete dead code and debris.

## Phase 4: frontend on a component library (Mantine by default, unless Pranjal picks otherwise)
- [ ] 4a. Add a typed API client generated from OpenAPI, TanStack Query and one SSE hook.
- [ ] 4b. Add the library, an AppShell and per-zone routes.
- [ ] 4c. Port Chat and Research.
- [ ] 4d. Port Portfolio, Briefing, Watchlists, Library and Settings, and delete the old CSS.
- [ ] 4e. Add ESLint, Prettier and Vitest, plus a frontend CI job.

## Phase 5: treat it as an ML system (after the "ready for features" check-in)
- Build an eval harness, and log recommendations so their calibration can be scored.
