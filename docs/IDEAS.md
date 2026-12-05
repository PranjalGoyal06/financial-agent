# Feature ideas (parked until the revamp is done)

These came up during the revamp. They are deliberately not implemented. Pick them up after the "ready for features" check-in.

- **Corporate actions feed.** `match_fifo` already accepts splits. Feed it split and bonus history (yfinance `Ticker.splits`) during tradebook import, so holdings stay correct across splits.
- **Pre-tradebook holdings.** Oversells now produce warnings. Let the user enter an opening balance (quantity and cost) for shares bought before the tradebook starts.
- **Free cloud LLM providers.** Add OpenRouter's free models and NVIDIA NIM as OpenAI-compatible providers behind the config-driven model routing, so testing doesn't depend on a single key.
- **Auto-title chat sessions.** Every session is still called "New Chat". Name it from the first message (one cheap LLM call, or the first few words).
- **Response models for the dict endpoints.** Portfolio, watchlists, research and artifacts return plain dicts, so their frontend types in `src/api/types.ts` are written by hand. Pydantic response models would make the generated client cover them too.
- **`/research` slash command in chat.** The old UI had one; the new composer offers compare, recommend and create-artifact only. Bring it back if starting runs from chat is wanted.
- **Score the track record.** Use `recommendation_log` to compute hit rate and return-vs-Nifty per verdict at 1, 3 and 6 months, and show it on the Research page.
- **Fix grouped citations in enforcement.** `validate_citations` only matches single ids (`[a]`), so grouped citations like `[a, b]` skip the check entirely. The eval harness counts them and finds unresolved ids in recent ticker reports.
- **Portfolio-level evidence.** The portfolio synthesis cites ticker evidence ids that aren't in the portfolio's own stored pack, so only about 19% of its citations resolve. Store the merged pack, or validate against the union of ticker packs.
