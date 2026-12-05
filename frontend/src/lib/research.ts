import type { ResearchEvent, RunStatus } from "../api/types";

export type StageStatus = "pending" | "running" | "completed" | "warning" | "failed" | "skipped";

/** Top-level research graph nodes, in execution order. */
export const PIPELINE: { id: string; label: string; description: string }[] = [
  { id: "plan_macro_sector", label: "Plan", description: "Resolve the watchlist and group it by sector." },
  {
    id: "collect_macro_sector",
    label: "Macro & sector evidence",
    description: "Search for market-wide and sector news.",
  },
  {
    id: "macro_synthesis",
    label: "Macro view",
    description: "Summarise the macro environment from evidence.",
  },
  { id: "sector_synthesis", label: "Sector views", description: "Tailwinds and headwinds per sector." },
  {
    id: "discover_screen",
    label: "Discovery",
    description: "Screen for new candidates outside the watchlist.",
  },
  {
    id: "plan_tickers",
    label: "Pick tickers",
    description: "Merge holdings and discoveries into the ticker list.",
  },
  {
    id: "research_ticker",
    label: "Per-ticker research",
    description:
      "Each ticker runs in parallel: collect, triage, follow-up, draft, critique, revise, CIO, citations.",
  },
  {
    id: "reconcile_with_prior",
    label: "Drift check",
    description: "Compare against the previous run's conclusions.",
  },
  {
    id: "portfolio_synthesis",
    label: "Portfolio view",
    description: "Combine the ticker theses into a portfolio briefing.",
  },
  { id: "persist", label: "Save", description: "Store reports, evidence and recommendations." },
];

/** Steps inside one ticker's research, keyed by the event node that reports them. */
export const TICKER_STEPS: { node: string; label: string }[] = [
  { node: "collect_tickers_round1", label: "Collect" },
  { node: "evidence_triage", label: "Triage" },
  { node: "collect_tickers_round2", label: "Follow-up" },
  { node: "ts_draft", label: "Draft" },
  { node: "ts_critique", label: "Critique" },
  { node: "ts_revise", label: "Revise" },
  { node: "ts_cio", label: "CIO" },
  { node: "ts_validate", label: "Citations" },
];

const TICKER_NODES = new Set([...TICKER_STEPS.map((s) => s.node), "ticker_synthesis"]);

export interface TickerProgress {
  ticker: string;
  step: string; // label of the current or last step
  status: StageStatus;
  issues: string[];
}

export interface RunView {
  status: RunStatus | "pending";
  stages: Record<string, StageStatus>;
  tickers: TickerProgress[];
  issues: { node: string; target?: string | null; summary: string }[];
  summary?: string;
}

const TERMINAL: Record<string, RunStatus> = {
  run_completed: "completed",
  run_failed: "failed",
  run_cancelled: "cancelled",
};

/** Runs logged before events carried a target: recover the ticker from the summary text. */
export function tickerOf(ev: ResearchEvent): string | null {
  if (ev.target) return ev.target;
  const s = ev.summary ?? "";
  const m = s.match(/\bfor ([A-Z0-9&^.-]+)\b/) ?? s.match(/^([A-Z0-9&^.-]+):/);
  return m ? m[1] : null;
}

function statusFor(eventType: string, current: StageStatus | undefined): StageStatus | undefined {
  switch (eventType) {
    case "node_start":
      return current === "failed" ? current : "running";
    case "node_complete":
      return current === "failed" || current === "warning" ? current : "completed";
    case "node_skipped":
      return "skipped";
    case "node_warning":
    case "node_fallback":
      return current === "failed" ? current : "warning";
    case "node_error":
    case "exception":
      return "failed";
    default:
      return undefined;
  }
}

export function deriveRunView(events: ResearchEvent[]): RunView {
  const stages: Record<string, StageStatus> = {};
  const tickers = new Map<string, TickerProgress>();
  const issues: RunView["issues"] = [];
  let status: RunView["status"] = events.length ? "running" : "pending";
  let summary: string | undefined;

  for (const ev of events) {
    const node = ev.node ?? "";
    if (TERMINAL[ev.event_type]) {
      status = TERMINAL[ev.event_type];
      // The server's closing event repeats the status without a summary.
      summary = ev.summary ?? summary;
      continue;
    }
    // Events after a terminal one mean the run was resumed.
    if (status !== "running") {
      status = "running";
      summary = undefined;
    }

    if (ev.event_type === "node_error" || ev.event_type === "exception" || ev.event_type === "node_warning") {
      issues.push({ node, target: ev.target, summary: ev.summary ?? ev.event_type });
    }

    if (TICKER_NODES.has(node)) {
      const ticker = tickerOf(ev);
      if (stages.research_ticker !== "failed") stages.research_ticker = "running";
      if (!ticker) continue;
      const entry = tickers.get(ticker) ?? {
        ticker,
        step: "Queued",
        status: "pending" as StageStatus,
        issues: [],
      };
      const step = TICKER_STEPS.find((s) => s.node === node);
      if (node === "ticker_synthesis") {
        if (ev.event_type === "progress") {
          entry.step = "Done";
          if (entry.status !== "failed" && entry.status !== "warning") entry.status = "completed";
        }
        if (ev.event_type === "node_skipped") {
          entry.status = "skipped";
          entry.step = "Skipped";
        }
      } else if (step) {
        if (ev.event_type === "node_start") {
          entry.step = step.label;
          if (entry.status === "pending" || entry.status === "completed") entry.status = "running";
        }
        if (ev.event_type === "node_error" || ev.event_type === "node_warning") {
          entry.issues.push(ev.summary ?? `${step.label} failed`);
          // A failed draft or revise ends the ticker; other steps degrade it.
          entry.status =
            node === "ts_draft" || node === "ts_revise"
              ? "failed"
              : entry.status === "failed"
                ? "failed"
                : "warning";
        }
      }
      tickers.set(ticker, entry);
      continue;
    }

    if (PIPELINE.some((p) => p.id === node)) {
      const next = statusFor(ev.event_type, stages[node]);
      if (next) stages[node] = next;
      // Reaching the drift step means every ticker branch has returned.
      if (node === "reconcile_with_prior" && stages.research_ticker === "running")
        stages.research_ticker = "completed";
    }
  }

  if (status === "completed" && stages.research_ticker === "running") stages.research_ticker = "completed";
  if (status === "failed" || status === "cancelled") {
    const end: StageStatus = status === "failed" ? "failed" : "skipped";
    for (const key of Object.keys(stages)) if (stages[key] === "running") stages[key] = end;
    for (const t of tickers.values()) if (t.status === "running") t.status = end;
  }
  return { status, stages, tickers: [...tickers.values()], issues, summary };
}

export const RUN_COLOR: Record<string, string> = {
  running: "blue",
  completed: "teal",
  failed: "red",
  cancelled: "gray",
  pending: "gray",
};
