import type { Artifact } from "../../api/types";
import { artifactKind, groupByDay } from "./library";

const art = (p: Partial<Artifact>): Artifact => ({
  id: Math.random().toString(),
  title: "t",
  source_type: "research",
  source_ref_id: null,
  content_markdown: "",
  tags: [],
  metadata_json: null,
  created_at: null,
  ...p,
});

describe("library helpers", () => {
  it("labels artifacts by source and type", () => {
    expect(artifactKind(art({ tags: ["type:ticker"] }))).toBe("Research · ticker");
    expect(artifactKind(art({ source_type: "chat_create" }))).toBe("Chat");
    expect(
      artifactKind(art({ source_type: "user_upload", metadata_json: { artifact_type: "report" } })),
    ).toBe("Upload · report");
  });
  it("groups newest day first with relative labels", () => {
    const now = new Date(2026, 11, 6, 12);
    const groups = groupByDay(
      [
        art({ title: "old", created_at: new Date(2026, 11, 1, 9).toISOString() }),
        art({ title: "today", created_at: new Date(2026, 11, 6, 8).toISOString() }),
        art({ title: "yday", created_at: new Date(2026, 11, 5, 8).toISOString() }),
        art({ title: "none" }),
      ],
      now,
    );
    expect(groups.map((g) => g.label.split(",")[0])).toEqual(["Today", "Yesterday", "Tuesday", "Undated"]);
  });
});
