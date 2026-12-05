import { Badge, Text } from "@mantine/core";

import { formatPct, titleCase } from "../lib/format";

function stanceColor(rec: string | null | undefined): string {
  const r = (rec ?? "").toLowerCase();
  if (r.includes("buy") || r === "add") return "teal";
  if (r.includes("sell") || r.includes("reduce") || r.includes("avoid")) return "red";
  if (r === "hold" || r === "watch" || r === "no_action") return "yellow";
  return "gray";
}

export function StanceBadge({
  rec,
  size = "sm",
}: {
  rec: string | null | undefined;
  size?: "xs" | "sm" | "md";
}) {
  return (
    <Badge color={stanceColor(rec)} variant="light" size={size}>
      {titleCase(rec ?? "unknown")}
    </Badge>
  );
}

/** A signed percentage in green or red. */
export function Change({ pct, fw = 500 }: { pct: number | null | undefined; fw?: number }) {
  if (pct === null || pct === undefined)
    return (
      <Text span c="dimmed">
        –
      </Text>
    );
  return (
    <Text span fw={fw} c={pct >= 0 ? "teal" : "red"}>
      {formatPct(pct)}
    </Text>
  );
}
