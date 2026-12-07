import { screen } from "@testing-library/react";
import { vi } from "vitest";

import type { TrackRecordSummary } from "../../api/types";
import { renderWithProviders } from "../../test/render";
import { formatHitRate } from "../../lib/format";
import { TrackRecord } from "./TrackRecord";

const summary: TrackRecordSummary = {
  as_of: "2026-12-07",
  benchmark: "^NSEI",
  horizons: [1, 3, 6],
  total_verdicts: 3,
  by_verdict: [
    {
      recommendation: "buy",
      months: 1,
      scored: 2,
      hits: 1,
      hit_rate: 0.5,
      mean_return_pct: 6,
      mean_excess_pct: 1,
    },
  ],
  overall: [1, 3, 6].map((months) => ({
    recommendation: "directional",
    months,
    scored: months === 1 ? 3 : 0,
    hits: months === 1 ? 2 : 0,
    hit_rate: months === 1 ? 0.6667 : null,
    mean_return_pct: null,
    mean_excess_pct: null,
  })),
  calibration: [{ low: 70, high: 79, months: 1, scored: 2, hits: 2, hit_rate: 1 }],
  tickers: [{ ticker: "TCS.NS", verdicts: 2, latest_recommendation: "buy", latest_on: "2026-11-01" }],
};

vi.mock("../../api/queries", () => ({
  useTrackRecord: () => ({ data: summary, isLoading: false, error: null, refetch: vi.fn() }),
  useTickerTrackRecord: () => ({ data: undefined, isLoading: false, error: null }),
}));

describe("TrackRecord", () => {
  it("formats hit rates", () => {
    expect(formatHitRate(0.6667)).toBe("67%");
    expect(formatHitRate(null)).toBe("–");
  });

  it("renders the summary tables", () => {
    renderWithProviders(<TrackRecord />);
    expect(screen.getByText("Track record")).toBeInTheDocument();
    expect(screen.getByText("67%")).toBeInTheDocument();
    expect(screen.getByText("70–79")).toBeInTheDocument();
    expect(screen.getByText("TCS.NS")).toBeInTheDocument();
  });
});
