import type { Artifact } from "../../api/types";

/** "Research · ticker", "Chat", "Upload · report" from tags, metadata and source. */
export function artifactKind(a: Artifact): string {
  const tag = a.tags?.find((t) => t.startsWith("type:"))?.slice(5);
  const meta = (a.metadata_json?.artifact_type as string | undefined) ?? undefined;
  const type = tag ?? meta;
  if (a.source_type === "research") return type ? `Research · ${type}` : "Research";
  if (a.source_type === "chat_create") return "Chat";
  if (a.source_type === "user_upload") return type ? `Upload · ${type}` : "Upload";
  return type ?? a.source_type;
}

export interface DayGroup {
  key: string;
  label: string;
  items: Artifact[];
}

/** Group newest first by calendar day, with "Today" and "Yesterday" labels. */
export function groupByDay(items: Artifact[], now: Date = new Date()): DayGroup[] {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const groups = new Map<string, DayGroup & { t: number }>();
  for (const a of items) {
    const d = a.created_at ? new Date(a.created_at) : null;
    const valid = d && !Number.isNaN(d.getTime());
    const day = valid ? new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() : 0;
    const key = valid ? String(day) : "unknown";
    if (!groups.has(key)) {
      const diff = Math.round((today - day) / 86_400_000);
      const label = !valid
        ? "Undated"
        : diff === 0
          ? "Today"
          : diff === 1
            ? "Yesterday"
            : d.toLocaleDateString("en-IN", {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric",
              });
      groups.set(key, { key, label, items: [], t: day });
    }
    groups.get(key)!.items.push(a);
  }
  return [...groups.values()]
    .sort((a, b) => b.t - a.t)
    .map(({ key, label, items }) => ({
      key,
      label,
      items: items.sort((x, y) => (y.created_at ?? "").localeCompare(x.created_at ?? "")),
    }));
}
