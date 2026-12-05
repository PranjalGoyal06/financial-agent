import {
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Paper,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { Link, useNavigate } from "react-router-dom";

import { useBriefing } from "../../api/queries";
import type { Briefing as BriefingData } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { Change, StanceBadge } from "../../components/Stance";
import { formatNumber, formatSignedInr } from "../../lib/format";

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Paper withBorder p="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Text fw={600} mt={4}>
        {children}
      </Text>
    </Paper>
  );
}

function Climate({ climate }: { climate: BriefingData["climate"] }) {
  const { nifty50, india_vix, holdings_breadth: breadth, portfolio_net_pnl: pnl } = climate;
  return (
    <SimpleGrid cols={{ base: 2, md: 4 }}>
      <Stat label="Nifty 50">
        {nifty50.price != null ? formatNumber(nifty50.price) : "–"} <Change pct={nifty50.day_change_pct} />
      </Stat>
      <Stat label="India VIX">
        {india_vix.value != null ? india_vix.value.toFixed(2) : "–"}{" "}
        <Text span size="sm" c="dimmed">
          {india_vix.tier}
        </Text>
      </Stat>
      <Stat label="Holdings breadth">
        <Text span c="teal">
          {breadth.advancers} up
        </Text>{" "}
        ·{" "}
        <Text span c="red">
          {breadth.decliners} down
        </Text>
      </Stat>
      <Stat label="Portfolio P&L">
        <Text span c={pnl.amount >= 0 ? "teal" : "red"}>
          {formatSignedInr(pnl.amount)}
        </Text>{" "}
        <Change pct={pnl.pct} fw={400} />
      </Stat>
    </SimpleGrid>
  );
}

export function Briefing({ onAsk }: { onAsk: (prompt: string) => void }) {
  const navigate = useNavigate();
  const { data, isLoading, error, refetch } = useBriefing();

  return (
    <QueryState isLoading={isLoading} error={error} onRetry={() => refetch()}>
      {data && (
        <Stack gap="lg">
          <Text c="dimmed">
            {data.greeting.greeting}. Markets{" "}
            {data.greeting.market_status === "closed"
              ? `closed ${data.greeting.market_closed_relative_time}`
              : "are open"}
            {" · "}last research ran {data.greeting.research_run_relative_time}
          </Text>
          <Climate climate={data.climate} />

          <div>
            <Group justify="space-between" mb="sm">
              <Title order={4}>Action desk</Title>
              {data.action_desk.has_overflow && (
                <Text size="sm" c="dimmed">
                  Showing {data.action_desk.cards.length} of {data.action_desk.total_qualifying}
                </Text>
              )}
            </Group>
            {data.action_desk.cards.length === 0 ? (
              <Paper withBorder p="lg" ta="center">
                <Text c="dimmed" mb="sm">
                  Nothing crossed your threshold today.
                </Text>
                <Button variant="light" onClick={() => navigate("/research")}>
                  Run research
                </Button>
              </Paper>
            ) : (
              <SimpleGrid cols={{ base: 1, md: 2 }}>
                {data.action_desk.cards.map((card) => (
                  <Card key={`${card.ticker}-${card.run_id}`}>
                    <Group justify="space-between" mb="xs">
                      <Text fw={700}>{card.ticker}</Text>
                      <Group gap={6}>
                        <StanceBadge rec={card.recommendation} />
                        <Badge variant="outline" color="gray" size="sm">
                          {card.confidence_tier} confidence
                        </Badge>
                      </Group>
                    </Group>
                    {card.change_context && (
                      <Text size="xs" c="yellow" mb={4}>
                        {card.change_context}
                      </Text>
                    )}
                    <Text size="sm" fw={500}>
                      {card.headline}
                    </Text>
                    <Text size="sm" c="dimmed" mt={6}>
                      <Text span fw={600}>
                        Bear case:{" "}
                      </Text>
                      {card.bear_case_snippet}
                    </Text>
                    <Group justify="flex-end" mt="sm" gap="xs">
                      <Button
                        size="xs"
                        variant="subtle"
                        onClick={() => onAsk(`Explain the recommendation for $${card.ticker}`)}
                      >
                        Ask about it
                      </Button>
                      <Button size="xs" variant="default" component={Link} to={`/research/${card.run_id}`}>
                        Research run
                      </Button>
                    </Group>
                  </Card>
                ))}
              </SimpleGrid>
            )}
            {data.no_action.count > 0 && (
              <Text size="sm" c="dimmed" mt="sm">
                {data.no_action.count} other holdings reviewed, no action needed.{" "}
                <Anchor component={Link} to="/portfolio" size="sm">
                  See portfolio
                </Anchor>
              </Text>
            )}
          </div>

          {data.top_news.length > 0 && (
            <div>
              <Title order={4} mb="sm">
                Latest evidence
              </Title>
              <ScrollArea type="auto" offsetScrollbars>
                <Group wrap="nowrap" align="stretch">
                  {data.top_news.map((n) => (
                    <Card
                      key={n.id}
                      component="a"
                      href={n.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      w={280}
                      style={{ flexShrink: 0 }}
                    >
                      <Group gap={6} mb={6}>
                        <Badge size="xs" variant="light">
                          {n.target}
                        </Badge>
                        <Text size="xs" c="dimmed" truncate>
                          {n.source}
                        </Text>
                      </Group>
                      <Text size="sm" fw={600} lineClamp={2}>
                        {n.title}
                      </Text>
                      <Text size="xs" c="dimmed" lineClamp={3} mt={4}>
                        {n.summary}
                      </Text>
                    </Card>
                  ))}
                </Group>
              </ScrollArea>
            </div>
          )}
        </Stack>
      )}
    </QueryState>
  );
}
