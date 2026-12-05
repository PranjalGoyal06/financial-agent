import { confidencePercent, formatPct, formatSignedInr, relativeTime, titleCase } from "./format";

describe("format", () => {
  it("formats signed money and percentages", () => {
    expect(formatSignedInr(1200)).toBe("+₹1,200");
    expect(formatSignedInr(-45.5)).toBe("−₹45.5");
    expect(formatPct(5)).toBe("+5.00%");
    expect(formatPct(-1.234, 1)).toBe("-1.2%");
    expect(formatPct(null)).toBe("–");
  });
  it("normalises confidence from 0–1 or 0–100", () => {
    expect(confidencePercent(0.68)).toBe(68);
    expect(confidencePercent(68)).toBe(68);
    expect(confidencePercent(null)).toBeNull();
  });
  it("describes elapsed time", () => {
    const now = new Date("2026-12-06T12:00:00Z");
    expect(relativeTime("2026-12-06T11:59:40Z", now)).toBe("just now");
    expect(relativeTime("2026-12-06T09:00:00Z", now)).toBe("3h ago");
    expect(relativeTime("2026-12-04T12:00:00Z", now)).toBe("2d ago");
  });
  it("title-cases snake case", () => {
    expect(titleCase("no_action")).toBe("No Action");
  });
});
