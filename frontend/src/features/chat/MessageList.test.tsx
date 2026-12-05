import { screen } from "@testing-library/react";

import { renderWithProviders } from "../../test/render";
import { MessageView } from "./MessageList";

describe("MessageView", () => {
  it("renders a stored comparison card and a recommendation card", () => {
    renderWithProviders(
      <MessageView
        message={{
          id: "1",
          role: "assistant",
          blocks: [
            { type: "text", text: "**Done**" },
            {
              type: "card",
              envelope: {
                command: "compare",
                payload: {
                  tickers: ["HDFCBANK", "ICICIBANK"],
                  rows: [
                    {
                      dimension: "Valuation",
                      value_a: "P/E 18",
                      value_b: "P/E 20",
                      lean: "A",
                      note: "Cheaper",
                    },
                  ],
                  overall_summary: "ICICI grows faster",
                  confidence_tier: "High",
                },
              },
            },
            {
              type: "card",
              envelope: {
                type: "recommendation_card",
                card: {
                  ticker: "TCS",
                  recommendation: "reduce",
                  rationale: "Rich valuation",
                  confidence_score: 0.68,
                },
              },
            },
          ],
        }}
      />,
    );
    expect(screen.getByText("Done").tagName).toBe("STRONG");
    expect(screen.getByText("Valuation")).toBeInTheDocument();
    expect(screen.getByText("ICICI grows faster")).toBeInTheDocument();
    expect(screen.getByText("Reduce")).toBeInTheDocument();
    expect(screen.getByText("68% conviction")).toBeInTheDocument();
  });

  it("sanitises markdown from the model", () => {
    const { container } = renderWithProviders(
      <MessageView
        message={{
          id: "2",
          role: "assistant",
          blocks: [{ type: "text", text: '<img src=x onerror="alert(1)">hi' }],
        }}
      />,
    );
    expect(container.querySelector("img")?.getAttribute("onerror")).toBeNull();
  });
});
