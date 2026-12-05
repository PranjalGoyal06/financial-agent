export interface Mention {
  type: "command" | "ticker" | "watchlist" | "artifact";
  id: string;
  label: string;
}

export interface Suggestion extends Mention {
  token: string; // what gets inserted after the trigger character
  hint?: string;
}

export type Trigger = { char: "/" | "$" | "@"; query: string; start: number } | null;

const TRIGGER = /(?:^|\s)([/$@])([\w&.-]*)$/;

/** Find an open trigger ("/", "$" or "@") right before the cursor. */
export function findTrigger(text: string, cursor: number): Trigger {
  const m = text.slice(0, cursor).match(TRIGGER);
  if (!m) return null;
  return { char: m[1] as "/" | "$" | "@", query: m[2], start: cursor - m[2].length - 1 };
}
