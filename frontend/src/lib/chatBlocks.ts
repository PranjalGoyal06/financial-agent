import type { ChatMessage } from "../api/types";

export interface TextBlock {
  type: "text";
  text: string;
}

export interface ToolBlock {
  type: "tool_call";
  name: string;
  summary: string;
  input: Record<string, unknown>;
  output?: string;
  status: "running" | "done" | "failed";
}

/** A command card as the backend emits it (compare/create_artifact envelope or a recommendation card). */
export type CardEnvelope = Record<string, unknown>;

export interface CardBlock {
  type: "card";
  envelope: CardEnvelope;
}

export type ContentBlock = TextBlock | ToolBlock | CardBlock;

export interface UiMessage {
  id: string;
  role: "user" | "assistant" | "error";
  text?: string;
  blocks?: ContentBlock[];
}

export function appendToken(blocks: ContentBlock[], token: string): ContentBlock[] {
  const last = blocks[blocks.length - 1];
  if (last?.type === "text") return [...blocks.slice(0, -1), { type: "text", text: last.text + token }];
  return [...blocks, { type: "text", text: token }];
}

export function startTool(
  blocks: ContentBlock[],
  name: string,
  input: Record<string, unknown>,
): ContentBlock[] {
  return [...blocks, { type: "tool_call", name, input, summary: "", status: "running" }];
}

/** Resolve the most recent running call of this tool. */
export function finishTool(
  blocks: ContentBlock[],
  name: string,
  status: "done" | "failed",
  summary: string,
  output: string,
): ContentBlock[] {
  for (let i = blocks.length - 1; i >= 0; i--) {
    const b = blocks[i];
    if (b.type === "tool_call" && b.name === name && b.status === "running") {
      const next = blocks.slice();
      next[i] = { ...b, status, summary, output };
      return next;
    }
  }
  return blocks;
}

/** Mark calls still running as interrupted (the stream ended or was stopped). */
export function interruptRunning(blocks: ContentBlock[]): ContentBlock[] {
  return blocks.map((b) =>
    b.type === "tool_call" && b.status === "running"
      ? { ...b, status: "failed" as const, summary: "Interrupted", output: "The tool call was interrupted." }
      : b,
  );
}

export type ChatStreamEvent =
  | { event: "run_start"; data: { thread_id?: string } }
  | { event: "token"; data: { token: string } }
  | { event: "tool_call"; data: { name: string; input?: Record<string, unknown> } }
  | {
      event: "tool_result";
      data: { name: string; status: "done" | "failed"; summary: string; output?: string };
    }
  | { event: "card_render"; data: CardEnvelope }
  | { event: "error"; data: { message: string } }
  | { event: "session_title"; data: { thread_id: string; title: string } }
  | { event: "final"; data: { model?: string } };

/** Fold one chat stream event into the draft blocks. Errors are surfaced by the caller. */
export function applyChatEvent(blocks: ContentBlock[], ev: ChatStreamEvent): ContentBlock[] {
  switch (ev.event) {
    case "token":
      return appendToken(blocks, ev.data.token);
    case "tool_call":
      return startTool(blocks, ev.data.name, ev.data.input ?? {});
    case "tool_result":
      return finishTool(blocks, ev.data.name, ev.data.status, ev.data.summary, ev.data.output ?? "");
    case "card_render":
      return [...blocks, { type: "card", envelope: ev.data }];
    default:
      return blocks;
  }
}

/**
 * The stored assistant text ends with a compact copy of each card
 * ("\n[compare card] {...}") so the model can refer back to it; the UI shows
 * the card itself instead.
 */
export function stripCardSummaries(content: string): string {
  return content.replace(/\n\[[\w-]+ card\] [\s\S]*$/, "").trim();
}

interface StoredToolCalls {
  calls?: { name: string; input?: Record<string, unknown>; id?: string }[];
}

/** Rebuild the UI transcript from stored history: tool rows, text and cards per assistant turn. */
export function messagesFromHistory(history: ChatMessage[]): UiMessage[] {
  const out: UiMessage[] = [];
  let toolRows: ChatMessage[] = [];

  for (const m of history) {
    if (m.role === "user") {
      out.push({ id: m.id, role: "user", text: m.content });
      toolRows = [];
    } else if (m.role === "tool") {
      toolRows.push(m);
    } else if (m.role === "assistant") {
      const blocks: ContentBlock[] = [];
      const calls = (m.tool_calls as StoredToolCalls | null | undefined)?.calls ?? [];
      const used = new Set<string>();
      for (const call of calls) {
        const row = toolRows.find((r) => r.tool_call_id === call.id && !used.has(r.id));
        if (row) used.add(row.id);
        blocks.push({
          type: "tool_call",
          name: call.name,
          input: call.input ?? {},
          summary: "",
          output: row?.content,
          status: row ? "done" : "failed",
        });
      }
      for (const row of toolRows) {
        if (!used.has(row.id)) {
          blocks.push({
            type: "tool_call",
            name: row.tool_name ?? "tool",
            input: {},
            summary: "",
            output: row.content,
            status: "done",
          });
        }
      }
      const text = stripCardSummaries(m.content ?? "");
      if (text) blocks.push({ type: "text", text });
      for (const envelope of m.blocks_json ?? []) blocks.push({ type: "card", envelope });
      out.push({ id: m.id, role: "assistant", blocks });
      toolRows = [];
    }
  }
  return out;
}
