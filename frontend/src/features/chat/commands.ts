/** Slash commands the backend routes (app/chat/commands.py). */
export const COMMANDS = [
  { id: "compare", description: "Compare two stocks side by side, e.g. /compare $TCS $INFY" },
  { id: "recommend", description: "A live buy/hold/sell stance for one stock" },
  { id: "create-artifact", description: "Save a report to the library from this chat or fresh research" },
] as const;
