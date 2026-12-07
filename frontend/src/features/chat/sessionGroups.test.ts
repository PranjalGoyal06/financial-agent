import { groupSessions } from "./sessionGroups";

const now = new Date(2026, 11, 7, 15, 0); // 7 Dec 2026, 15:00 local
const at = (daysAgo: number, hour = 10) => new Date(2026, 11, 7 - daysAgo, hour).toISOString();

describe("groupSessions", () => {
  it("puts pinned first and buckets the rest by local day", () => {
    const sessions = [
      { id: "today", updated_at: at(0, 9) },
      { id: "pinned-old", pinned: true, updated_at: at(40) },
      { id: "yesterday-late", updated_at: at(1, 23) },
      { id: "yesterday-early", updated_at: at(1, 0) },
      { id: "week", updated_at: at(6) },
      { id: "edge", updated_at: at(7) },
      { id: "older", updated_at: at(8) },
    ];
    const groups = groupSessions(sessions, now);
    expect(groups.map((g) => [g.label, g.sessions.map((s) => s.id)])).toEqual([
      ["Pinned", ["pinned-old"]],
      ["Today", ["today"]],
      ["Yesterday", ["yesterday-late", "yesterday-early"]],
      ["Previous 7 days", ["week", "edge"]],
      ["Older", ["older"]],
    ]);
  });

  it("leaves out empty groups", () => {
    expect(groupSessions([], now)).toEqual([]);
    expect(groupSessions([{ id: "a", updated_at: at(0) }], now).map((g) => g.label)).toEqual(["Today"]);
  });
});
