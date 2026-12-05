import { Accordion, Anchor, Badge, Drawer, Group, Loader, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";

import { fetchResearchArtifact } from "../../api/queries";
import { Markdown } from "../../components/Markdown";
import { StanceBadge } from "../../components/Stance";
import { confidencePercent } from "../../lib/format";

export interface ReportTarget {
  type: "macro" | "sector" | "ticker" | "portfolio";
  target?: string;
  title: string;
}

interface EvidenceRow {
  id?: string;
  title?: string;
  url?: string;
  source?: string;
  summary?: string;
}

function evidenceRows(raw: unknown): EvidenceRow[] {
  if (Array.isArray(raw)) return raw as EvidenceRow[];
  if (raw && typeof raw === "object" && Array.isArray((raw as { items?: unknown }).items)) {
    return (raw as { items: EvidenceRow[] }).items;
  }
  return [];
}

export function ReportDrawer({
  runId,
  report,
  onClose,
}: {
  runId: string;
  report: ReportTarget | null;
  onClose: () => void;
}) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["research", "artifact", runId, report?.type, report?.target],
    queryFn: () => fetchResearchArtifact(runId, report!.type, report!.target),
    enabled: !!report,
    retry: false,
  });
  const evidence = evidenceRows(data?.evidence_pack);
  const rec = (data as { recommendation?: string } | undefined)?.recommendation;
  const conf = confidencePercent((data as { confidence_score?: number } | undefined)?.confidence_score);

  return (
    <Drawer
      opened={!!report}
      onClose={onClose}
      position="right"
      size="xl"
      title={<Text fw={700}>{report?.title}</Text>}
    >
      {isLoading && <Loader size="sm" />}
      {error && (
        <Text c="dimmed" size="sm">
          No saved report for this step: {error.message}
        </Text>
      )}
      {data && (
        <Stack gap="md">
          {(rec || conf !== null) && (
            <Group gap="xs">
              {rec && <StanceBadge rec={rec} size="md" />}
              {conf !== null && <Badge variant="outline">{conf}% confidence</Badge>}
            </Group>
          )}
          <Markdown content={data.content_markdown ?? ""} />
          {evidence.length > 0 && (
            <Accordion variant="contained">
              <Accordion.Item value="evidence">
                <Accordion.Control>Evidence ({evidence.length})</Accordion.Control>
                <Accordion.Panel>
                  <Stack gap="xs">
                    {evidence.map((e, i) => (
                      <div key={e.id ?? i}>
                        <Group gap={6}>
                          {e.id && (
                            <Badge size="xs" variant="light" color="gray">
                              {e.id}
                            </Badge>
                          )}
                          {e.url ? (
                            <Anchor href={e.url} target="_blank" rel="noopener noreferrer" size="sm">
                              {e.title ?? e.url}
                            </Anchor>
                          ) : (
                            <Text size="sm">{e.title ?? e.source}</Text>
                          )}
                        </Group>
                        {e.summary && (
                          <Text size="xs" c="dimmed" lineClamp={3}>
                            {e.summary}
                          </Text>
                        )}
                      </div>
                    ))}
                  </Stack>
                </Accordion.Panel>
              </Accordion.Item>
            </Accordion>
          )}
        </Stack>
      )}
    </Drawer>
  );
}
