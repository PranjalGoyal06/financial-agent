import { Group, Indicator, Popover, Stack, Text, UnstyledButton } from "@mantine/core";

import { useHealth } from "../api/queries";
import { titleCase } from "../lib/format";

const COLOR: Record<string, string> = { healthy: "teal", degraded: "yellow" };

export function HealthIndicator() {
  const { data, error, isLoading } = useHealth();
  const status = error ? "offline" : isLoading ? "checking" : (data?.status ?? "unknown");
  const color = COLOR[status] ?? (isLoading ? "gray" : "red");

  return (
    <Popover position="bottom-end" withArrow shadow="md">
      <Popover.Target>
        <UnstyledButton aria-label="Service health">
          <Group gap={8}>
            <Indicator color={color} size={9} processing={status === "checking"} position="middle-center">
              <span />
            </Indicator>
            <Text size="sm" c="dimmed" visibleFrom="sm">
              {titleCase(status)}
            </Text>
          </Group>
        </UnstyledButton>
      </Popover.Target>
      <Popover.Dropdown>
        <Stack gap={6} miw={220}>
          {error && (
            <Text size="sm" c="red">
              {error.message}
            </Text>
          )}
          {Object.entries(data?.checks ?? {}).map(([name, check]) => (
            <Group key={name} justify="space-between" gap="lg">
              <Group gap={8}>
                <Indicator color={check.ok ? "teal" : "red"} size={8} position="middle-center">
                  <span />
                </Indicator>
                <Text size="sm">{titleCase(name)}</Text>
              </Group>
              <Text size="xs" c="dimmed">
                {check.latency_ms ? `${Math.round(check.latency_ms)} ms` : (check.message ?? "")}
              </Text>
            </Group>
          ))}
        </Stack>
      </Popover.Dropdown>
    </Popover>
  );
}
