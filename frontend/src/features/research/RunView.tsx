import {
  Accordion,
  Alert,
  Badge,
  Button,
  Code,
  Group,
  List,
  Loader,
  Paper,
  ScrollArea,
  SimpleGrid,
  Stack,
  Table,
  Text,
  ThemeIcon,
  Timeline,
  Title,
  Tooltip,
} from "@mantine/core";
import { AlertTriangle, Check, CircleDashed, FileText, Minus, Play, Square, X } from "lucide-react";
import { useState } from "react";

import { useResearchMutations, useResearchRuns, useRunStatus } from "../../api/queries";
import type { ResearchEvent } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { PIPELINE, RUN_COLOR, type StageStatus } from "../../lib/research";
import { ReportDrawer, type ReportTarget } from "./ReportDrawer";
import { useResearchEvents } from "./useResearchEvents";

const STATUS_COLOR: Record<StageStatus, string> = {
  pending: "gray",
  running: "blue",
  completed: "teal",
  warning: "yellow",
  failed: "red",
  skipped: "gray",
};

function StatusIcon({ status }: { status: StageStatus }) {
  if (status === "running") return <Loader size={12} color="white" />;
  if (status === "completed") return <Check size={12} />;
  if (status === "failed") return <X size={12} />;
  if (status === "warning") return <AlertTriangle size={12} />;
  if (status === "skipped") return <Minus size={12} />;
  return <CircleDashed size={12} />;
}

function EventLog({ events }: { events: ResearchEvent[] }) {
  const shown = events.filter((e) => e.event_type !== "api_traffic");
  return (
    <ScrollArea.Autosize mah={360}>
      <Stack gap={2}>
        {shown.map((e, i) => (
          <Group key={i} gap="xs" wrap="nowrap" align="flex-start">
            <Text size="xs" c="dimmed" ff="monospace" style={{ whiteSpace: "nowrap" }}>
              {new Date(e.timestamp).toLocaleTimeString()}
            </Text>
            <Code fz="xs">{e.node ?? "run"}</Code>
            <Text size="xs" c={e.level === "ERROR" || e.event_type === "node_error" ? "red" : undefined}>
              {e.target ? `[${e.target}] ` : ""}
              {e.summary ?? e.event_type}
            </Text>
          </Group>
        ))}
      </Stack>
    </ScrollArea.Autosize>
  );
}

export function RunView({ runId }: { runId: string }) {
  const { events, view, error, restart } = useResearchEvents(runId);
  const runs = useResearchRuns();
  const status = useRunStatus(runId);
  const { cancel, resume } = useResearchMutations();
  const [report, setReport] = useState<ReportTarget | null>(null);

  const run = runs.data?.find((r) => r.id === runId);
  const runStatus = view.status === "pending" ? (run?.status ?? "pending") : view.status;
  const runErrors = status.data?.errors ?? [];
  const finished = runStatus === "completed";

  return (
    <Stack gap="lg">
      <Group justify="space-between" wrap="wrap">
        <div>
          <Group gap="xs">
            <Title order={3}>{run?.title || `Run ${runId.slice(-6)}`}</Title>
            <Badge color={RUN_COLOR[runStatus]} variant="light">
              {runStatus}
            </Badge>
          </Group>
          <Text size="sm" c="dimmed">
            Started {formatDateTime(run?.started_at)}
            {run?.completed_at ? ` · finished ${formatDateTime(run.completed_at)}` : ""}
          </Text>
        </div>
        <Group gap="xs">
          {runStatus === "running" && (
            <Button
              color="red"
              variant="light"
              leftSection={<Square size={14} />}
              loading={cancel.isPending}
              onClick={() => cancel.mutate(runId)}
            >
              Stop
            </Button>
          )}
          {(runStatus === "failed" || runStatus === "cancelled") && (
            <Tooltip label="Continue from the last saved step">
              <Button
                variant="light"
                leftSection={<Play size={14} />}
                loading={resume.isPending}
                onClick={() => resume.mutate(runId, { onSuccess: restart })}
              >
                Resume
              </Button>
            </Tooltip>
          )}
          {finished && (
            <>
              <Button
                variant="default"
                leftSection={<FileText size={14} />}
                onClick={() => setReport({ type: "macro", title: "Macro view" })}
              >
                Macro
              </Button>
              <Button
                variant="default"
                leftSection={<FileText size={14} />}
                onClick={() => setReport({ type: "portfolio", title: "Portfolio view" })}
              >
                Portfolio
              </Button>
            </>
          )}
        </Group>
      </Group>

      {error && (
        <Alert color="red" title="Lost the live event stream">
          {error}
        </Alert>
      )}
      {view.summary && runStatus !== "running" && (
        <Alert color={RUN_COLOR[runStatus]} variant="light">
          {view.summary}
        </Alert>
      )}
      {runErrors.length > 0 && (
        <Alert
          color="yellow"
          icon={<AlertTriangle size={16} />}
          title={`${runErrors.length} section(s) failed`}
        >
          <List size="sm">
            {runErrors.map((e, i) => (
              <List.Item key={i}>{e}</List.Item>
            ))}
          </List>
        </Alert>
      )}

      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg">
        <Paper withBorder p="md">
          <Title order={5} mb="md">
            Pipeline
          </Title>
          <Timeline bulletSize={22} lineWidth={2}>
            {PIPELINE.map((stage) => {
              const s = view.stages[stage.id] ?? "pending";
              return (
                <Timeline.Item
                  key={stage.id}
                  title={
                    <Group gap="xs">
                      <Text size="sm" fw={600}>
                        {stage.label}
                      </Text>
                      {s !== "pending" && s !== "completed" && (
                        <Badge size="xs" color={STATUS_COLOR[s]} variant="light">
                          {s}
                        </Badge>
                      )}
                    </Group>
                  }
                  bullet={
                    <ThemeIcon
                      size={22}
                      radius="xl"
                      color={STATUS_COLOR[s]}
                      variant={s === "pending" ? "light" : "filled"}
                    >
                      <StatusIcon status={s} />
                    </ThemeIcon>
                  }
                >
                  <Text size="xs" c="dimmed">
                    {stage.description}
                  </Text>
                </Timeline.Item>
              );
            })}
          </Timeline>
        </Paper>

        <Paper withBorder p="md">
          <Group justify="space-between" mb="md">
            <Title order={5}>Tickers</Title>
            <Text size="xs" c="dimmed">
              {view.tickers.filter((t) => t.status === "completed").length} of {view.tickers.length} done
            </Text>
          </Group>
          {view.tickers.length === 0 ? (
            <Text size="sm" c="dimmed">
              Tickers appear here once per-ticker research starts.
            </Text>
          ) : (
            <Table verticalSpacing={6} highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Ticker</Table.Th>
                  <Table.Th>Step</Table.Th>
                  <Table.Th>Status</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {view.tickers.map((t) => (
                  <Table.Tr
                    key={t.ticker}
                    style={{ cursor: finished ? "pointer" : undefined }}
                    onClick={() =>
                      finished && setReport({ type: "ticker", target: t.ticker, title: t.ticker })
                    }
                  >
                    <Table.Td fw={600}>{t.ticker}</Table.Td>
                    <Table.Td>
                      <Text size="sm">{t.step}</Text>
                      {t.issues.map((issue, i) => (
                        <Text key={i} size="xs" c="yellow" lineClamp={2}>
                          {issue}
                        </Text>
                      ))}
                    </Table.Td>
                    <Table.Td>
                      <Badge size="sm" color={STATUS_COLOR[t.status]} variant="light">
                        {t.status}
                      </Badge>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
          {finished && view.tickers.length > 0 && (
            <Text size="xs" c="dimmed" mt="xs">
              Click a ticker to read its report.
            </Text>
          )}
        </Paper>
      </SimpleGrid>

      <Accordion variant="contained">
        <Accordion.Item value="log">
          <Accordion.Control>Event log ({events.length})</Accordion.Control>
          <Accordion.Panel>
            <EventLog events={events} />
          </Accordion.Panel>
        </Accordion.Item>
        {view.issues.length > 0 && (
          <Accordion.Item value="issues">
            <Accordion.Control>Warnings and errors ({view.issues.length})</Accordion.Control>
            <Accordion.Panel>
              <Stack gap={4}>
                {view.issues.map((i, k) => (
                  <Text key={k} size="sm">
                    <Code>{i.node}</Code> {i.target ? `[${i.target}] ` : ""}
                    {i.summary}
                  </Text>
                ))}
              </Stack>
            </Accordion.Panel>
          </Accordion.Item>
        )}
      </Accordion>

      <ReportDrawer runId={runId} report={report} onClose={() => setReport(null)} />
    </Stack>
  );
}
