import type { JSONContent } from "@tiptap/core";

import { researchTarget } from "./commands";
import { placeholderFor, serializeDoc, textDoc, toTokenAttrs } from "./mentions";

const token = (
  type: "command" | "ticker" | "watchlist" | "artifact",
  id: string,
  label = id,
  t = id,
): JSONContent => ({
  type: "mention",
  attrs: toTokenAttrs({ type, id, label, token: t }),
});
const text = (t: string): JSONContent => ({ type: "text", text: t });
const doc = (...paragraphs: JSONContent[][]): JSONContent => ({
  type: "doc",
  content: paragraphs.map((content) => ({ type: "paragraph", content })),
});

describe("serializeDoc", () => {
  it("turns tokens back into the message string the backend parses", () => {
    const { message, mentions } = serializeDoc(
      doc([
        token("command", "compare"),
        text(" "),
        token("ticker", "TCS.NS"),
        text(" "),
        token("ticker", "INFY.NS"),
      ]),
    );
    expect(message).toBe("/compare $TCS.NS $INFY.NS");
    expect(mentions).toEqual([
      { type: "command", id: "compare", label: "compare" },
      { type: "ticker", id: "TCS.NS", label: "TCS.NS" },
      { type: "ticker", id: "INFY.NS", label: "INFY.NS" },
    ]);
  });

  it("uses the token text, not the display label, and lists each mention once", () => {
    const { message, mentions } = serializeDoc(
      doc([
        text("Summarise "),
        token("artifact", "a1", "Q3 bank notes", "Q3_bank_notes"),
        text(" for "),
        token("watchlist", "banks", "Banks"),
        text(" and "),
        token("watchlist", "banks", "Banks"),
      ]),
    );
    expect(message).toBe("Summarise @Q3_bank_notes for @banks and @banks");
    expect(mentions).toEqual([
      { type: "artifact", id: "a1", label: "Q3 bank notes" },
      { type: "watchlist", id: "banks", label: "Banks" },
    ]);
  });

  it("keeps line breaks and trims the ends", () => {
    const { message } = serializeDoc(
      doc([text("  first line"), { type: "hardBreak" }, text("second line")], [text("third ")]),
    );
    expect(message).toBe("first line\nsecond line\nthird");
  });

  it("round-trips a plain prefill", () => {
    expect(serializeDoc(textDoc("Is HDFC Bank cheap?")).message).toBe("Is HDFC Bank cheap?");
    expect(serializeDoc(textDoc("")).message).toBe("");
  });
});

describe("researchTarget", () => {
  const lists = [{ id: "wl-1", slug: "banks" }];
  it("defaults to the portfolio and maps a watchlist mention to its id", () => {
    expect(researchTarget([{ type: "command", id: "research" }], lists)).toEqual({ watchlistId: null });
    expect(researchTarget([{ type: "watchlist", id: "banks" }], lists)).toEqual({ watchlistId: "wl-1" });
  });
  it("refuses tickers, several lists and unknown lists", () => {
    expect(researchTarget([{ type: "ticker", id: "TCS.NS" }], lists)).toHaveProperty("error");
    expect(
      researchTarget(
        [
          { type: "watchlist", id: "banks" },
          { type: "watchlist", id: "it" },
        ],
        lists,
      ),
    ).toHaveProperty("error");
    expect(researchTarget([{ type: "watchlist", id: "gone" }], lists)).toHaveProperty("error");
  });
});

describe("placeholderFor", () => {
  it("names the largest holding by cost", () => {
    const text = placeholderFor([
      { canonical_ticker: "ITC.NS", quantity: 100, avg_cost: 400 },
      { canonical_ticker: "RELIANCE.NS", quantity: 30, avg_cost: 2500 },
    ]);
    expect(text).toContain("$RELIANCE");
  });
  it("falls back to a generic hint without holdings", () => {
    expect(placeholderFor([])).toMatch(/^Ask anything/);
    expect(placeholderFor(undefined)).toMatch(/^Ask anything/);
  });
});
