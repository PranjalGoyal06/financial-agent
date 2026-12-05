# Feature ideas (parked until the revamp is done)

These came up during the revamp. They are deliberately not implemented. Pick them up after the "ready for features" check-in.

- **Corporate actions feed.** `match_fifo` already accepts splits. Feed it split and bonus history (yfinance `Ticker.splits`) during tradebook import, so holdings stay correct across splits.
- **Pre-tradebook holdings.** Oversells now produce warnings. Let the user enter an opening balance (quantity and cost) for shares bought before the tradebook starts.
- **Free cloud LLM providers.** Add OpenRouter's free models and NVIDIA NIM as OpenAI-compatible providers behind the config-driven model routing, so testing doesn't depend on a single key.
