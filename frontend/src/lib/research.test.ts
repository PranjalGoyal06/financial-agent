import type { ResearchEvent } from "../api/types";
import { deriveRunView, tickerOf } from "./research";

let t = 0;
const ev = (node: string, event_type: string, extra: Partial<ResearchEvent> = {}): ResearchEvent => ({
  timestamp: new Date(1_700_000_000_000 + t++ * 1000).toISOString(),
  node,
  event_type,
  ...extra,
});

describe("deriveRunView", () => {
  it("tracks top-level stages and per-ticker steps in parallel", () => {
    const view = deriveRunView([
      ev("plan_macro_sector", "node_start"),
      ev("plan_macro_sector", "node_complete"),
      ev("plan_tickers", "node_complete"),
      ev("collect_tickers_round1", "node_start", { target: "TCS.NS" }),
      ev("collect_tickers_round1", "node_start", { target: "INFY.NS" }),
      ev("ts_draft", "node_start", { target: "TCS.NS" }),
      ev("ts_critique", "node_error", { target: "INFY.NS", summary: "Critique failed for INFY.NS" }),
    ]);
    expect(view.status).toBe("running");
    expect(view.stages.plan_macro_sector).toBe("completed");
    expect(view.stages.research_ticker).toBe("running");
    const byTicker = Object.fromEntries(view.tickers.map((x) => [x.ticker, x]));
    expect(byTicker["TCS.NS"]).toMatchObject({ step: "Draft", status: "running" });
    expect(byTicker["INFY.NS"]).toMatchObject({ status: "warning", issues: ["Critique failed for INFY.NS"] });
    expect(view.issues).toHaveLength(1);
  });

  it("finishes the ticker stage when the drift step starts and the run completes", () => {
    const view = deriveRunView([
      ev("ts_draft", "node_start", { target: "TCS.NS" }),
      ev("ticker_synthesis", "progress", { target: "TCS.NS" }),
      ev("reconcile_with_prior", "node_start"),
      ev("reconcile_with_prior", "node_complete"),
      ev("persist", "node_complete"),
      ev("workflow", "run_completed", { summary: "Run completed" }),
    ]);
    expect(view.status).toBe("completed");
    expect(view.stages.research_ticker).toBe("completed");
    expect(view.tickers[0]).toMatchObject({ ticker: "TCS.NS", step: "Done", status: "completed" });
    expect(view.summary).toBe("Run completed");
  });

  it("marks running work failed when the run fails", () => {
    const view = deriveRunView([
      ev("macro_synthesis", "node_start"),
      ev("ts_draft", "node_start", { target: "TCS.NS" }),
      ev("workflow", "run_failed"),
    ]);
    expect(view.stages.macro_synthesis).toBe("failed");
    expect(view.tickers[0].status).toBe("failed");
  });

  it("lets the last terminal event win when a cancelled run was resumed", () => {
    const view = deriveRunView([
      ev("plan_macro_sector", "node_complete"),
      ev("workflow", "run_cancelled", { summary: "Run cancelled" }),
      ev("macro_synthesis", "node_start"),
      ev("persist", "node_complete"),
      ev("workflow", "run_completed", { summary: "Run completed" }),
      { timestamp: new Date().toISOString(), event_type: "run_completed" } as ResearchEvent,
    ]);
    expect(view.status).toBe("completed");
    expect(view.summary).toBe("Run completed");
  });

  it("shows a resumed run as running again", () => {
    const view = deriveRunView([
      ev("workflow", "run_cancelled", { summary: "Run cancelled" }),
      ev("macro_synthesis", "node_start"),
    ]);
    expect(view.status).toBe("running");
    expect(view.summary).toBeUndefined();
  });

  it("recovers the ticker from older events without a target", () => {
    expect(
      tickerOf({ timestamp: "", event_type: "node_start", summary: "Drafting thesis for HDFCBANK.NS" }),
    ).toBe("HDFCBANK.NS");
    expect(
      tickerOf({ timestamp: "", event_type: "node_complete", summary: "INFY.NS: 12 evidence items" }),
    ).toBe("INFY.NS");
  });
});
