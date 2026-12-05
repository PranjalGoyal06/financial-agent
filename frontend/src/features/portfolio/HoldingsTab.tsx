import { Anchor, Group, Paper, Progress, SimpleGrid, Stack, Table, Text, Tooltip } from "@mantine/core";
import { useState } from "react";
import { Link } from "react-router-dom";

import { useValuedPortfolio } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { Change, StanceBadge } from "../../components/Stance";
import { formatDate, formatInr, formatNumber, formatSignedInr } from "../../lib/format";
import { UploadTradebook } from "./UploadTradebook";

const STALE_MS = 48 * 3600 * 1000;

function Summary({ label, value, tone }: { label: string; value: string; tone?: "teal" | "red" }) {
  return (
    <Paper withBorder p="md">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Text size="xl" fw={700} c={tone} mt={4}>
        {value}
      </Text>
    </Paper>
  );
}

export function HoldingsTab() {
  const { data, isLoading, error, refetch } = useValuedPortfolio();
  const [now] = useState(() => Date.now());
  const tone = (v: number) => (v >= 0 ? "teal" : "red");

  return (
    <Stack gap="lg">
      <UploadTradebook />
      <QueryState isLoading={isLoading} error={error} onRetry={() => refetch()}>
        {data && data.holdings.length === 0 && (
          <Text c="dimmed">No holdings yet. Upload your tradebook to get started.</Text>
        )}
        {data && data.holdings.length > 0 && (
          <>
            <SimpleGrid cols={{ base: 1, sm: 3 }}>
              <Summary label="Market value" value={formatInr(data.summary.total_market_value)} />
              <Summary
                label="Unrealised P&L"
                value={formatSignedInr(data.summary.total_unrealized_pnl)}
                tone={tone(data.summary.total_unrealized_pnl)}
              />
              <Summary
                label="Realised P&L"
                value={formatSignedInr(data.summary.realized_pnl)}
                tone={tone(data.summary.realized_pnl)}
              />
            </SimpleGrid>
            <Paper withBorder>
              <Table.ScrollContainer minWidth={760}>
                <Table highlightOnHover verticalSpacing="sm">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Ticker</Table.Th>
                      <Table.Th ta="right">Qty</Table.Th>
                      <Table.Th ta="right">Avg cost</Table.Th>
                      <Table.Th ta="right">Value</Table.Th>
                      <Table.Th ta="right">P&L</Table.Th>
                      <Table.Th>AI stance</Table.Th>
                      <Table.Th>Confidence</Table.Th>
                      <Table.Th ta="right">Research</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.holdings.map((h) => {
                      const stale = h.last_updated && now - new Date(h.last_updated).getTime() > STALE_MS;
                      return (
                        <Table.Tr key={h.id}>
                          <Table.Td fw={600}>{h.canonical_ticker}</Table.Td>
                          <Table.Td ta="right">{formatNumber(h.quantity)}</Table.Td>
                          <Table.Td ta="right">{formatInr(h.avg_cost)}</Table.Td>
                          <Table.Td ta="right">{formatInr(h.market_value)}</Table.Td>
                          <Table.Td ta="right">
                            <Change pct={h.unrealized_pnl_pct} />
                          </Table.Td>
                          <Table.Td>
                            {h.recommendation ? (
                              <StanceBadge rec={h.recommendation} />
                            ) : (
                              <Text c="dimmed">–</Text>
                            )}
                          </Table.Td>
                          <Table.Td>
                            {h.confidence_score != null ? (
                              <Group gap={6} wrap="nowrap">
                                <Progress value={h.confidence_score} w={48} size="sm" />
                                <Text size="sm">{h.confidence_score}</Text>
                              </Group>
                            ) : (
                              <Text c="dimmed">–</Text>
                            )}
                          </Table.Td>
                          <Table.Td ta="right">
                            {h.run_id ? (
                              <Tooltip label={stale ? "Older than 48 hours" : "Open the research run"}>
                                <Anchor
                                  component={Link}
                                  to={`/research/${h.run_id}`}
                                  size="sm"
                                  c={stale ? "red" : undefined}
                                >
                                  {formatDate(h.last_updated)}
                                </Anchor>
                              </Tooltip>
                            ) : (
                              <Text size="sm" c="dimmed">
                                None
                              </Text>
                            )}
                          </Table.Td>
                        </Table.Tr>
                      );
                    })}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            </Paper>
          </>
        )}
      </QueryState>
    </Stack>
  );
}
