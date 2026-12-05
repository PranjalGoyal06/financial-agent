import type { ChatMessage } from "../api/types";
import {
  applyChatEvent,
  type ContentBlock,
  interruptRunning,
  messagesFromHistory,
  stripCardSummaries,
} from "./chatBlocks";

describe("applyChatEvent", () => {
  it("builds text, tool and card blocks from a stream", () => {
    let b: ContentBlock[] = [];
    b = applyChatEvent(b, { event: "tool_call", data: { name: "get_quote_tool", input: { ticker: "TCS" } } });
    b = applyChatEvent(b, {
      event: "tool_result",
      data: { name: "get_quote_tool", status: "done", summary: "TCS.NS: ₹3,000", output: "{}" },
    });
    b = applyChatEvent(b, { event: "token", data: { token: "TCS is " } });
    b = applyChatEvent(b, { event: "token", data: { token: "up." } });
    b = applyChatEvent(b, { event: "card_render", data: { command: "compare", payload: {} } });
    expect(b).toEqual([
      {
        type: "tool_call",
        name: "get_quote_tool",
        input: { ticker: "TCS" },
        summary: "TCS.NS: ₹3,000",
        output: "{}",
        status: "done",
      },
      { type: "text", text: "TCS is up." },
      { type: "card", envelope: { command: "compare", payload: {} } },
    ]);
  });

  it("resolves the latest running call of a repeated tool", () => {
    let b: ContentBlock[] = [];
    b = applyChatEvent(b, { event: "tool_call", data: { name: "q" } });
    b = applyChatEvent(b, {
      event: "tool_result",
      data: { name: "q", status: "done", summary: "first", output: "" },
    });
    b = applyChatEvent(b, { event: "tool_call", data: { name: "q" } });
    b = applyChatEvent(b, {
      event: "tool_result",
      data: { name: "q", status: "failed", summary: "second", output: "" },
    });
    expect(b.map((x) => (x.type === "tool_call" ? [x.status, x.summary] : null))).toEqual([
      ["done", "first"],
      ["failed", "second"],
    ]);
  });

  it("marks calls still running as interrupted", () => {
    const b = interruptRunning([{ type: "tool_call", name: "q", input: {}, summary: "", status: "running" }]);
    expect(b[0]).toMatchObject({ status: "failed", summary: "Interrupted" });
  });
});

describe("stored history", () => {
  const msg = (m: Partial<ChatMessage>): ChatMessage =>
    ({ id: Math.random().toString(), role: "user", content: "", created_at: "", ...m }) as ChatMessage;

  it("strips the card summary the backend appends for the model", () => {
    expect(stripCardSummaries('Sure!\n\n\n[compare card] {"rows": []}')).toBe("Sure!");
    expect(stripCardSummaries("No card here")).toBe("No card here");
  });

  it("rebuilds tool calls, text and cards per assistant turn", () => {
    const history = [
      msg({ role: "user", content: "Compare TCS and INFY" }),
      msg({ role: "tool", content: '{"price":1}', tool_call_id: "run-1", tool_name: "get_quote_tool" }),
      msg({
        role: "assistant",
        content: 'Here you go\n[compare card] {"x":1}',
        tool_calls: { calls: [{ name: "get_quote_tool", input: { ticker: "TCS" }, id: "run-1" }] },
        blocks_json: [{ command: "compare", payload: { tickers: ["TCS", "INFY"] } }],
      }),
    ];
    const ui = messagesFromHistory(history);
    expect(ui).toHaveLength(2);
    expect(ui[0]).toMatchObject({ role: "user", text: "Compare TCS and INFY" });
    expect(ui[1].blocks).toEqual([
      {
        type: "tool_call",
        name: "get_quote_tool",
        input: { ticker: "TCS" },
        summary: "",
        output: '{"price":1}',
        status: "done",
      },
      { type: "text", text: "Here you go" },
      { type: "card", envelope: { command: "compare", payload: { tickers: ["TCS", "INFY"] } } },
    ]);
  });
});
