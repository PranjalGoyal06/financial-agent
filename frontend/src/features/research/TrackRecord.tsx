import { Group, Paper, SimpleGrid, Stack, Table, Text, Title, Tooltip } from "@mantine/core";
import { useState } from "react";

import { useTickerTrackRecord, useTrackRecord } from "../../api/queries";
import type { TickerTrackRecord, VerdictHorizonStats } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { Change, StanceBadge } from "../../components/Stance";
import { formatDate, formatHitRate } from "../../lib/format";

const num = { fontVariantNumeric: "tabular-nums" } as const;

function SectionTitle({ children }: { children: string }) {
  return (
    <Text size="xs" fw={600} c="dimmed" tt="uppercase">
      {children}
    </Text>
  );
}

/** "62% · +1.4% (n=8)" for one verdict at one horizon. */
function StatCell({ stat }: { stat: VerdictHorizonStats | undefined }) {
  if (!stat || stat.scored === 0)
    return (
      <Table.Td c="dimmed" style={num}>
        –
      </Table.Td>
    );
  return (
    <Table.Td style={num}>
      <Tooltip
        label={`${stat.hits} of ${stat.scored} right; mean return ${stat.mean_return_pct?.toFixed(2)}%`}
      >
        <span>
          {formatHitRate(stat.hit_rate)} · <Change pct={stat.mean_excess_pct} fw={400} />{" "}
          <Text span size="xs" c="dimmed">
            n={stat.scored}
          </Text>
        </span>
      </Tooltip>
    </Table.Td>
  );
}

function TickerDetail({ record }: { record: TickerTrackRecord }) {
  return (
    <Table striped withTableBorder fz="xs" verticalSpacing={4}>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Date</Table.Th>
          <Table.Th>Verdict</Table.Th>
          <Table.Th>Conf.</Table.Th>
          {[1, 3, 6].map((m) => (
            <Table.Th key={m}>{m}m excess</Table.Th>
          ))}
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {record.verdicts.map((v) => (
          <Table.Tr key={v.id}>
            <Table.Td style={num}>{formatDate(v.recommended_on)}</Table.Td>
            <Table.Td>
              <StanceBadge rec={v.recommendation} size="xs" />
            </Table.Td>
            <Table.Td style={num}>{v.confidence_score ?? "–"}</Table.Td>
            {[1, 3, 6].map((m) => {
              const o = v.outcomes.find((x) => x.months === m);
              if (!o)
                return (
                  <Table.Td key={m} c="dimmed">
                    {v.note && m === 1 ? v.note : "–"}
                  </Table.Td>
                );
              return (
                <Table.Td key={m} style={num}>
                  <Tooltip
                    label={`${formatDate(o.start_date)} → ${formatDate(o.end_date)}: stock ${o.stock_return_pct.toFixed(2)}%, Nifty ${o.benchmark_return_pct.toFixed(2)}%`}
                  >
                    <span>
                      <Change pct={o.excess_return_pct} fw={400} />{" "}
                      {o.correct === null ? null : (
                        <Text span size="xs" c={o.correct ? "teal" : "red"}>
                          {o.correct ? "right" : "wrong"}
                        </Text>
                      )}
                    </span>
                  </Tooltip>
                </Table.Td>
              );
            })}
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

/** How past research verdicts did against the Nifty 50. */
export function TrackRecord() {
  const summary = useTrackRecord();
  const [ticker, setTicker] = useState<string | null>(null);
  const detail = useTickerTrackRecord(ticker);
  const data = summary.data;
  const horizons = data?.horizons ?? [1, 3, 6];
  const verdicts = [...new Set(data?.by_verdict.map((s) => s.recommendation) ?? [])];
  const stat = (rec: string, m: number) =>
    data?.by_verdict.find((s) => s.recommendation === rec && s.months === m);
  const buckets = [...new Map((data?.calibration ?? []).map((r) => [r.low, r])).values()];

  return (
    <QueryState isLoading={summary.isLoading} error={summary.error} onRetry={() => summary.refetch()}>
      {data && (
        <Stack gap="md">
          <Group justify="space-between" align="baseline">
            <Title order={4}>Track record</Title>
            <Text size="xs" c="dimmed">
              {data.total_verdicts} verdicts vs Nifty 50 · as of {formatDate(data.as_of)}
            </Text>
          </Group>

          {data.total_verdicts === 0 ? (
            <Text size="sm" c="dimmed">
              No verdicts logged yet. Each research run records its calls here, and they are scored once a
              month has passed.
            </Text>
          ) : (
            <>
              <SimpleGrid cols={3} spacing="xs">
                {data.overall.map((o) => (
                  <Paper key={o.months} withBorder p="xs">
                    <Text size="xs" c="dimmed">
                      {o.months}m directional calls
                    </Text>
                    <Group gap="xs" align="baseline">
                      <Text fw={600} style={num}>
                        {formatHitRate(o.hit_rate)}
                      </Text>
                      <Text size="xs" style={num}>
                        <Change pct={o.mean_excess_pct} fw={400} /> excess
                      </Text>
                      <Text size="xs" c="dimmed">
                        n={o.scored}
                      </Text>
                    </Group>
                  </Paper>
                ))}
              </SimpleGrid>

              <Stack gap={4}>
                <SectionTitle>By verdict (hit rate · mean excess)</SectionTitle>
                <Table striped withTableBorder fz="xs" verticalSpacing={4}>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Verdict</Table.Th>
                      {horizons.map((m) => (
                        <Table.Th key={m}>{m}m</Table.Th>
                      ))}
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {verdicts.length === 0 && (
                      <Table.Tr>
                        <Table.Td colSpan={horizons.length + 1} c="dimmed">
                          No verdict is a month old yet.
                        </Table.Td>
                      </Table.Tr>
                    )}
                    {verdicts.map((rec) => (
                      <Table.Tr key={rec}>
                        <Table.Td>
                          <StanceBadge rec={rec} size="xs" />
                        </Table.Td>
                        {horizons.map((m) => (
                          <StatCell key={m} stat={stat(rec, m)} />
                        ))}
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>

              <Stack gap={4}>
                <SectionTitle>Calibration (confidence → hit rate)</SectionTitle>
                <Table striped withTableBorder fz="xs" verticalSpacing={4}>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Confidence</Table.Th>
                      {horizons.map((m) => (
                        <Table.Th key={m}>{m}m</Table.Th>
                      ))}
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {buckets.map((b) => (
                      <Table.Tr key={b.low}>
                        <Table.Td style={num}>
                          {b.low}–{b.high}
                        </Table.Td>
                        {horizons.map((m) => {
                          const r = data.calibration.find((c) => c.low === b.low && c.months === m);
                          return (
                            <Table.Td key={m} style={num} c={r?.scored ? undefined : "dimmed"}>
                              {formatHitRate(r?.hit_rate)}
                              {r?.scored ? (
                                <Text span size="xs" c="dimmed">
                                  {" "}
                                  n={r.scored}
                                </Text>
                              ) : null}
                            </Table.Td>
                          );
                        })}
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>

              <Stack gap={4}>
                <SectionTitle>By stock</SectionTitle>
                <Table highlightOnHover withTableBorder fz="xs" verticalSpacing={4}>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Ticker</Table.Th>
                      <Table.Th>Verdicts</Table.Th>
                      <Table.Th>Latest</Table.Th>
                      <Table.Th>On</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.tickers.map((t) => (
                      <Table.Tr
                        key={t.ticker}
                        onClick={() => setTicker(t.ticker === ticker ? null : t.ticker)}
                        style={{ cursor: "pointer" }}
                        bg={t.ticker === ticker ? "var(--mantine-color-default-hover)" : undefined}
                      >
                        <Table.Td fw={500}>{t.ticker}</Table.Td>
                        <Table.Td style={num}>{t.verdicts}</Table.Td>
                        <Table.Td>
                          <StanceBadge rec={t.latest_recommendation} size="xs" />
                        </Table.Td>
                        <Table.Td style={num}>{formatDate(t.latest_on)}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>

              {ticker && (
                <Stack gap={4}>
                  <SectionTitle>{`${ticker} verdicts`}</SectionTitle>
                  <QueryState isLoading={detail.isLoading} error={detail.error}>
                    {detail.data && <TickerDetail record={detail.data} />}
                  </QueryState>
                </Stack>
              )}
            </>
          )}
        </Stack>
      )}
    </QueryState>
  );
}
