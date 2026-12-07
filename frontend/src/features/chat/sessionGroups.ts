export interface GroupableSession {
  id: string;
  pinned?: boolean;
  updated_at: string;
}

export interface SessionGroup<T> {
  label: "Pinned" | "Today" | "Yesterday" | "Previous 7 days" | "Older";
  sessions: T[];
}

function startOfDay(d: Date, daysBack = 0): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() - daysBack).getTime();
}

/**
 * Sidebar groups: pinned sessions first, then by the local day of last
 * activity. Order inside a group follows the input (newest first from the
 * API); empty groups are left out.
 */
export function groupSessions<T extends GroupableSession>(
  sessions: T[],
  now: Date = new Date(),
): SessionGroup<T>[] {
  const today = startOfDay(now);
  const yesterday = startOfDay(now, 1);
  const weekAgo = startOfDay(now, 7);
  const groups: SessionGroup<T>[] = [
    { label: "Pinned", sessions: [] },
    { label: "Today", sessions: [] },
    { label: "Yesterday", sessions: [] },
    { label: "Previous 7 days", sessions: [] },
    { label: "Older", sessions: [] },
  ];
  for (const s of sessions) {
    const day = startOfDay(new Date(s.updated_at));
    const index = s.pinned ? 0 : day >= today ? 1 : day >= yesterday ? 2 : day >= weekAgo ? 3 : 4;
    groups[index].sessions.push(s);
  }
  return groups.filter((g) => g.sessions.length > 0);
}
