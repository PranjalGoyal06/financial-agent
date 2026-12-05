import { Button, Code, Group, Modal, SegmentedControl, Select, Stack, Text, TextInput } from "@mantine/core";
import { useState } from "react";

import { buildCron, DAYS, type Freq } from "./cron";

interface Props {
  opened: boolean;
  onClose: () => void;
  watchlistName?: string;
  onSchedule: (cron: string) => Promise<unknown>;
}

export function ScheduleModal({ opened, onClose, watchlistName, onSchedule }: Props) {
  const [freq, setFreq] = useState<Freq>("weekdays");
  const [time, setTime] = useState("07:00");
  const [day, setDay] = useState(1);
  const [custom, setCustom] = useState("0 7 * * 1-5");
  const [saving, setSaving] = useState(false);
  const { cron, text, valid } = buildCron(freq, time, day, custom);

  return (
    <Modal opened={opened} onClose={onClose} title="Schedule research" centered>
      <Stack>
        <Text size="sm" c="dimmed">
          Runs against {watchlistName ?? "your portfolio"} in the worker process (server time).
        </Text>
        <SegmentedControl
          value={freq}
          onChange={(v) => setFreq(v as Freq)}
          data={[
            { label: "Weekdays", value: "weekdays" },
            { label: "Daily", value: "daily" },
            { label: "Weekly", value: "weekly" },
            { label: "Monthly", value: "monthly" },
            { label: "Cron", value: "custom" },
          ]}
          fullWidth
        />
        {freq === "custom" ? (
          <TextInput
            label="Cron expression"
            value={custom}
            onChange={(e) => setCustom(e.currentTarget.value)}
          />
        ) : (
          <Group grow>
            {freq === "weekly" && (
              <Select
                label="Day"
                data={DAYS.map((d, i) => ({ value: String(i), label: d }))}
                value={String(day)}
                onChange={(v) => setDay(Number(v ?? 1))}
                allowDeselect={false}
              />
            )}
            <TextInput
              label="Time"
              type="time"
              value={time}
              onChange={(e) => setTime(e.currentTarget.value || "07:00")}
            />
          </Group>
        )}
        <Text size="sm">
          {text} <Code>{cron}</Code>
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!valid}
            loading={saving}
            onClick={async () => {
              setSaving(true);
              try {
                await onSchedule(cron);
                onClose();
              } finally {
                setSaving(false);
              }
            }}
          >
            Schedule
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}
