import { Alert, Anchor, Badge, Card, Group, Progress, Stack, Table, Text } from "@mantine/core";
import { Check, FileText } from "lucide-react";
import { Link } from "react-router-dom";

import { StanceBadge } from "../../../components/Stance";
import type { CardEnvelope } from "../../../lib/chatBlocks";
import { confidencePercent } from "../../../lib/format";

type Row = {
  dimension: string;
  value_a?: string | null;
  value_b?: string | null;
  lean: string;
  note: string;
};

function ComparisonCard({ payload }: { payload: Record<string, unknown> }) {
  const tickers = (payload.tickers as string[]) ?? [];
  const rows = (payload.rows as Row[]) ?? [];
  if (tickers.length !== 2) return null;
  const [a, b] = tickers;
  const win = (lean: string, side: "A" | "B") =>
    lean === side ? (
      <Group gap={4} wrap="nowrap">
        <Check size={14} color="var(--mantine-color-teal-5)" />
      </Group>
    ) : null;
  return (
    <Card>
      <Group justify="space-between" mb="sm">
        <Group gap="xs">
          <Badge size="lg" variant="light">
            {a}
          </Badge>
          <Text c="dimmed" size="sm">
            vs
          </Text>
          <Badge size="lg" variant="light">
            {b}
          </Badge>
        </Group>
        <Badge variant="outline" color="gray">
          {String(payload.confidence_tier ?? "unknown")} confidence
        </Badge>
      </Group>
      <Table.ScrollContainer minWidth={560}>
        <Table verticalSpacing="xs" fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Dimension</Table.Th>
              <Table.Th>{a}</Table.Th>
              <Table.Th>{b}</Table.Th>
              <Table.Th>Why</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((r, i) => (
              <Table.Tr key={i}>
                <Table.Td fw={500}>{r.dimension}</Table.Td>
                <Table.Td>
                  <Group gap={4} wrap="nowrap">
                    {win(r.lean, "A")}
                    {r.value_a ?? "–"}
                  </Group>
                </Table.Td>
                <Table.Td>
                  <Group gap={4} wrap="nowrap">
                    {win(r.lean, "B")}
                    {r.value_b ?? "–"}
                  </Group>
                </Table.Td>
                <Table.Td c="dimmed">{r.note}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="sm" mt="sm">
        <Text span fw={600}>
          Summary:{" "}
        </Text>
        {String(payload.overall_summary ?? "")}
      </Text>
    </Card>
  );
}

function ArtifactCard({ payload }: { payload: Record<string, unknown> }) {
  const fresh = payload.source_context === "fresh_analysis";
  return (
    <Card>
      <Group justify="space-between" mb="xs" wrap="nowrap">
        <Group gap="xs" wrap="nowrap">
          <FileText size={18} />
          <Text fw={600}>{String(payload.title ?? "Artifact")}</Text>
        </Group>
        <Badge variant="light" color={fresh ? "teal" : "gray"}>
          {fresh ? "Fresh analysis" : "Chat summary"}
        </Badge>
      </Group>
      <Text size="sm" c="dimmed" lineClamp={4}>
        {String(payload.content_preview ?? "")}
      </Text>
      <Group justify="space-between" mt="sm">
        <Text size="xs" c="dimmed">
          {String(payload.filename ?? "")}
        </Text>
        <Anchor
          component={Link}
          to={`/library?q=${encodeURIComponent(String(payload.title ?? ""))}`}
          size="sm"
        >
          Open in library
        </Anchor>
      </Group>
    </Card>
  );
}

function RecommendationCard({ card }: { card: Record<string, unknown> }) {
  const conf = confidencePercent(card.confidence_score as number | null);
  return (
    <Card>
      <Group justify="space-between" mb="sm">
        <Group gap="xs">
          <Badge size="lg" variant="light">
            {String(card.ticker)}
          </Badge>
          <StanceBadge rec={String(card.recommendation ?? "hold")} size="md" />
        </Group>
        {conf !== null && (
          <Stack gap={2} w={140}>
            <Text size="xs" c="dimmed" ta="right">
              {conf}% conviction
            </Text>
            <Progress value={conf} size="sm" />
          </Stack>
        )}
      </Group>
      <Text size="sm">{String(card.rationale ?? "")}</Text>
      {Boolean(card.based_on_prior_research) && (
        <Text size="xs" c="dimmed" mt="sm">
          Grounded in research run{" "}
          {card.run_id ? (
            <Anchor component={Link} to={`/research/${String(card.run_id)}`} size="xs">
              {String(card.run_id)}
            </Anchor>
          ) : (
            "(unknown)"
          )}
        </Text>
      )}
    </Card>
  );
}

/** Render a stored or streamed command card by its envelope shape. */
export function CardView({ envelope }: { envelope: CardEnvelope }) {
  if (envelope.type === "recommendation_card" && envelope.card) {
    return <RecommendationCard card={envelope.card as Record<string, unknown>} />;
  }
  const payload = (envelope.payload ?? {}) as Record<string, unknown>;
  if (envelope.command === "compare") return <ComparisonCard payload={payload} />;
  if (envelope.command === "create_artifact") return <ArtifactCard payload={payload} />;
  return (
    <Alert color="gray" title="Unsupported card">
      This card type ({String(envelope.command ?? envelope.type ?? "unknown")}) has no view yet.
    </Alert>
  );
}
