/**
 * Slash commands. All but /research are routed by the backend
 * (app/chat/commands.py); /research starts a run through the research API.
 */
export const COMMANDS = [
  { id: "compare", description: "Compare two stocks side by side, e.g. /compare $TCS $INFY" },
  { id: "recommend", description: "A live buy/hold/sell stance for one stock" },
  { id: "create-artifact", description: "Save a report to the library from this chat or fresh research" },
  { id: "research", description: "Start deep research on a watchlist (@list) or your portfolio" },
] as const;

/** Analysis lenses: optional focus sent with a message as structured fields. */
export const LENSES = [
  { id: "fundamentals", label: "Fundamentals" },
  { id: "technicals", label: "Technicals" },
  { id: "valuation", label: "Valuation" },
  { id: "risk", label: "Risk" },
  { id: "news", label: "News" },
] as const;

export type Lens = (typeof LENSES)[number]["id"];

interface MentionLike {
  type: string;
  id: string;
}

/**
 * What a /research message runs on. The research API takes one watchlist
 * (none means the portfolio), so tickers cannot scope a run.
 */
export function researchTarget(
  mentions: MentionLike[],
  watchlists: { id: string; slug: string }[],
): { watchlistId: string | null } | { error: string } {
  if (mentions.some((m) => m.type === "ticker")) {
    return {
      error: "Research runs on a watchlist. Mention one with @, or leave it out to use your portfolio.",
    };
  }
  const lists = mentions.filter((m) => m.type === "watchlist");
  if (lists.length > 1) return { error: "Mention one watchlist per research run." };
  if (lists.length === 0) return { watchlistId: null };
  const match = watchlists.find((w) => w.slug === lists[0].id || w.id === lists[0].id);
  return match ? { watchlistId: match.id } : { error: "That watchlist no longer exists." };
}
