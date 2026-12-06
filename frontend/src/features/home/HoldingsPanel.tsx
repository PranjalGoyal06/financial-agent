import { ActionIcon, Card, Group, Stack, Text, Title, Tooltip } from "@mantine/core";
import { RefreshCw, X } from "lucide-react";

import { usePortfolio, useQuotes } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { Sparkline } from "../../components/Sparkline";
import { Change } from "../../components/Stance";
import { formatInr, formatNumber, formatSignedInr } from "../../lib/format";

/** Compact holdings list with live prices, shown in the collapsible right sidebar. */
export function HoldingsPanel({ onClose }: { onClose?: () => void }) {
  const portfolio = usePortfolio();
  const holdings = portfolio.data?.holdings ?? [];
  const quotes = useQuotes(holdings.length > 0);

  return (
    <Stack gap="sm">
      <Group justify="space-between">
        <Group gap={4}>
          <Title order={4}>Holdings</Title>
          <Tooltip label="Refresh prices">
            <ActionIcon
              variant="subtle"
              aria-label="Refresh prices"
              onClick={() => quotes.refetch()}
              loading={quotes.isFetching}
            >
              <RefreshCw size={16} />
            </ActionIcon>
          </Tooltip>
        </Group>
        {onClose && (
          <Tooltip label="Hide holdings">
            <ActionIcon variant="subtle" color="gray" aria-label="Hide holdings" onClick={onClose}>
              <X size={18} />
            </ActionIcon>
          </Tooltip>
        )}
      </Group>
      <QueryState isLoading={portfolio.isLoading} error={portfolio.error} onRetry={() => portfolio.refetch()}>
        {holdings.length === 0 && (
          <Text size="sm" c="dimmed">
            No holdings yet. Upload a tradebook on the Portfolio page.
          </Text>
        )}
        {holdings.map((h) => {
          const q = quotes.data?.[h.canonical_ticker];
          const pnl = q?.price ? (q.price - h.avg_cost) * h.quantity : null;
          const pnlPct = q?.price && h.avg_cost ? ((q.price - h.avg_cost) / h.avg_cost) * 100 : null;
          return (
            <Card key={h.id} padding="sm">
              <Group justify="space-between" wrap="nowrap">
                <div>
                  <Text fw={600}>{h.canonical_ticker}</Text>
                  <Text size="xs" c="dimmed">
                    {formatNumber(h.quantity)} @ {formatInr(h.avg_cost)}
                  </Text>
                </div>
                <Group gap="sm" wrap="nowrap">
                  {q?.sparkline && <Sparkline data={q.sparkline} />}
                  <Stack gap={0} align="flex-end">
                    <Text size="sm" fw={500}>
                      {q?.error ? "–" : formatInr(q?.price)}
                    </Text>
                    <Text size="xs">
                      <Change pct={pnlPct} fw={400} />
                    </Text>
                  </Stack>
                </Group>
              </Group>
              {pnl !== null && (
                <Text size="xs" c={pnl >= 0 ? "teal" : "red"} ta="right" mt={2}>
                  {formatSignedInr(pnl)}
                </Text>
              )}
            </Card>
          );
        })}
      </QueryState>
    </Stack>
  );
}
