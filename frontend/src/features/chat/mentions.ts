import type { JSONContent } from "@tiptap/core";

export type TokenKind = "command" | "ticker" | "watchlist" | "artifact";

export interface Mention {
  type: TokenKind;
  id: string;
  label: string;
}

/** A menu entry; picking it inserts an atomic token into the composer. */
export interface Suggestion extends Mention {
  token: string; // the text after the trigger character in the sent message
  hint?: string;
}

/** Attributes stored on a token node in the composer document. */
export interface TokenAttrs {
  id: string;
  label: string;
  token: string;
  kind: TokenKind;
  mentionSuggestionChar: string;
}

export const TRIGGER: Record<TokenKind, "/" | "$" | "@"> = {
  command: "/",
  ticker: "$",
  watchlist: "@",
  artifact: "@",
};

/** The text a token stands for in the message string, e.g. "/compare", "$TCS.NS", "@banks". */
export function tokenText(attrs: Pick<TokenAttrs, "kind" | "token">): string {
  return `${TRIGGER[attrs.kind]}${attrs.token}`;
}

export function toTokenAttrs(s: Suggestion): TokenAttrs {
  return { id: s.id, label: s.label, token: s.token, kind: s.type, mentionSuggestionChar: TRIGGER[s.type] };
}

/**
 * Serialize the composer document to the plain message string the backend
 * already parses ("/compare $TCS $INFY ..."), plus the structured mentions.
 * Paragraphs and hard breaks become newlines; each token becomes its trigger
 * character and token text.
 */
export function serializeDoc(doc: JSONContent): { message: string; mentions: Mention[] } {
  const seen = new Map<string, Mention>();
  const paragraphs = (doc.content ?? []).map((block) =>
    (block.content ?? [])
      .map((node) => {
        if (node.type === "text") return node.text ?? "";
        if (node.type === "hardBreak") return "\n";
        if (node.type === "mention" && node.attrs) {
          const a = node.attrs as TokenAttrs;
          const text = tokenText(a);
          if (!seen.has(text)) seen.set(text, { type: a.kind, id: a.id, label: a.label });
          return text;
        }
        return "";
      })
      .join(""),
  );
  const message = paragraphs
    .join("\n")
    .replace(/\u00a0/g, " ")
    .trim();
  return { message, mentions: [...seen.values()] };
}

/** A starting document holding plain text (e.g. a prefilled question). */
export function textDoc(text: string): JSONContent {
  return { type: "doc", content: [{ type: "paragraph", content: text ? [{ type: "text", text }] : [] }] };
}

interface HoldingLike {
  canonical_ticker: string;
  quantity: number;
  avg_cost: number;
}

/** Placeholder that names the user's largest holding by cost, when there is one. */
export function placeholderFor(holdings: HoldingLike[] | undefined): string {
  const top = [...(holdings ?? [])].sort((a, b) => b.quantity * b.avg_cost - a.quantity * a.avg_cost)[0];
  if (!top) return "Ask anything. Type / for commands, $ for stocks, @ for watchlists";
  const symbol = top.canonical_ticker.replace(/\.(NS|BO)$/, "");
  return `Ask about $${symbol} or your portfolio. / for commands, $ for stocks, @ for lists`;
}
