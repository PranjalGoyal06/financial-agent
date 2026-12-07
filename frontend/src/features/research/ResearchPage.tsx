import {
  ActionIcon,
  Box,
  Button,
  Group,
  Menu,
  NavLink,
  ScrollArea,
  SegmentedControl,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { modals } from "@mantine/modals";
import { notifications } from "@mantine/notifications";
import { CalendarClock, Clock, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { useResearchMutations, useResearchRuns, useSchedules, useWatchlists } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { formatDateTime } from "../../lib/format";
import { RUN_COLOR } from "../../lib/research";
import { RunView } from "./RunView";
import { ScheduleModal } from "./ScheduleModal";
import { SchedulesModal } from "./SchedulesModal";
import { TrackRecord } from "./TrackRecord";

export default function ResearchPage() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const runs = useResearchRuns();
  const watchlists = useWatchlists();
  const schedules = useSchedules();
  const m = useResearchMutations();
  const [picked, setWatchlistId] = useState<string | null>(null);
  const [scheduleOpen, schedule] = useDisclosure(false);
  const [listOpen, list] = useDisclosure(false);
  const [view, setView] = useState<"run" | "track-record">("run");

  // Default to the portfolio watchlist.
  const fallback = watchlists.data?.find((w) => w.type === "portfolio") ?? watchlists.data?.[0];
  const watchlistId = picked ?? fallback?.id ?? null;

  // Open the latest run when none is selected.
  useEffect(() => {
    if (!runId && runs.data?.length) navigate(`/research/${runs.data[0].id}`, { replace: true });
  }, [runId, runs.data, navigate]);

  function rename(id: string, current: string) {
    let value = current;
    modals.openConfirmModal({
      title: "Rename run",
      children: (
        <TextInput data-autofocus defaultValue={current} onChange={(e) => (value = e.currentTarget.value)} />
      ),
      labels: { confirm: "Save", cancel: "Cancel" },
      onConfirm: () => value.trim() && m.rename.mutate({ id, title: value.trim() }),
    });
  }

  function remove(id: string) {
    modals.openConfirmModal({
      title: "Delete this run?",
      children: <Text size="sm">Its event log is deleted; saved reports stay in the library.</Text>,
      labels: { confirm: "Delete", cancel: "Cancel" },
      confirmProps: { color: "red" },
      onConfirm: () => m.remove.mutate(id, { onSuccess: () => id === runId && navigate("/research") }),
    });
  }

  const watchlistName = watchlists.data?.find((w) => w.id === watchlistId)?.name;

  return (
    <Group align="stretch" gap={0} wrap="nowrap" style={{ flex: 1, minHeight: 0 }}>
      <Box
        w={280}
        visibleFrom="md"
        style={{
          borderRight: "1px solid var(--mantine-color-default-border)",
          display: "flex",
          flexDirection: "column",
        }}
      >
        <Stack gap="xs" p="sm" style={{ flex: 1, minHeight: 0 }}>
          <Text size="xs" fw={600} c="dimmed" tt="uppercase" px={4}>
            Runs
          </Text>
          <ScrollArea style={{ flex: 1 }} offsetScrollbars>
            <QueryState isLoading={runs.isLoading} error={runs.error}>
              <Stack gap={2}>
                {runs.data?.length === 0 && (
                  <Text size="sm" c="dimmed" px={4}>
                    No runs yet.
                  </Text>
                )}
                {runs.data?.map((r) => (
                  <Group key={r.id} gap={0} wrap="nowrap">
                    <NavLink
                      active={r.id === runId}
                      onClick={() => {
                        setView("run");
                        navigate(`/research/${r.id}`);
                      }}
                      label={
                        <Text size="sm" truncate>
                          {r.title || `Run ${r.id.slice(-6)}`}
                        </Text>
                      }
                      description={formatDateTime(r.started_at)}
                      leftSection={
                        <Box
                          w={8}
                          h={8}
                          style={{
                            borderRadius: 8,
                            background: `var(--mantine-color-${RUN_COLOR[r.status]}-6)`,
                          }}
                        />
                      }
                      style={{ borderRadius: 6, flex: 1, minWidth: 0 }}
                    />
                    <Menu position="bottom-end" withinPortal>
                      <Menu.Target>
                        <ActionIcon variant="subtle" color="gray" size="sm" aria-label="Run actions">
                          <MoreHorizontal size={14} />
                        </ActionIcon>
                      </Menu.Target>
                      <Menu.Dropdown>
                        <Menu.Item
                          leftSection={<Pencil size={14} />}
                          onClick={() => rename(r.id, r.title ?? "")}
                        >
                          Rename
                        </Menu.Item>
                        <Menu.Item
                          color="red"
                          leftSection={<Trash2 size={14} />}
                          onClick={() => remove(r.id)}
                        >
                          Delete
                        </Menu.Item>
                      </Menu.Dropdown>
                    </Menu>
                  </Group>
                ))}
              </Stack>
            </QueryState>
          </ScrollArea>
        </Stack>
      </Box>

      <ScrollArea style={{ flex: 1, minWidth: 0 }}>
        <Stack p="lg" gap="lg">
          <Group justify="space-between" wrap="wrap">
            <Title order={2}>Research</Title>
            <Group gap="xs">
              <Select
                aria-label="Watchlist to research"
                w={200}
                data={(watchlists.data ?? []).map((w) => ({ value: w.id, label: w.name }))}
                value={watchlistId}
                onChange={setWatchlistId}
                allowDeselect={false}
              />
              <Button variant="default" leftSection={<Clock size={16} />} onClick={schedule.open}>
                Schedule
              </Button>
              <Button variant="default" leftSection={<CalendarClock size={16} />} onClick={list.open}>
                Schedules{schedules.data?.length ? ` (${schedules.data.length})` : ""}
              </Button>
              <Button
                leftSection={<Plus size={16} />}
                loading={m.trigger.isPending}
                onClick={() =>
                  m.trigger.mutate(watchlistId, { onSuccess: (r) => navigate(`/research/${r.run_id}`) })
                }
              >
                New run
              </Button>
            </Group>
          </Group>
          <SegmentedControl
            size="xs"
            w="fit-content"
            value={view}
            onChange={(v) => setView(v as typeof view)}
            data={[
              { value: "run", label: "Run" },
              { value: "track-record", label: "Track record" },
            ]}
          />
          {view === "track-record" ? (
            <TrackRecord />
          ) : runId ? (
            <RunView key={runId} runId={runId} />
          ) : (
            <Text c="dimmed">Start a run to research your portfolio or a watchlist.</Text>
          )}
        </Stack>
      </ScrollArea>

      <ScheduleModal
        opened={scheduleOpen}
        onClose={schedule.close}
        watchlistName={watchlistName}
        onSchedule={(cron) =>
          m.schedule.mutateAsync(
            { cron, watchlistId },
            { onSuccess: () => notifications.show({ color: "teal", message: "Research scheduled." }) },
          )
        }
      />
      <SchedulesModal opened={listOpen} onClose={list.close} />
    </Group>
  );
}
