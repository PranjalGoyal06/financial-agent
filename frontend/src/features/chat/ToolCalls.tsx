import { Accordion, Badge, Code, Group, Loader, ScrollArea, Tabs, Text, ThemeIcon } from "@mantine/core";
import { AlertCircle, BarChart3, Briefcase, Check, Globe, LineChart, Search, Wrench } from "lucide-react";

import type { ToolBlock } from "../../lib/chatBlocks";

function toolMeta(name: string) {
  const n = name.replace(/_tool$/, "");
  if (n.includes("quote")) return { label: "Market quote", icon: LineChart };
  if (n.includes("historical")) return { label: "Price history", icon: BarChart3 };
  if (n.includes("metric") || n.includes("fundamental")) return { label: "Metrics", icon: BarChart3 };
  if (n.includes("search") || n.includes("news") || n.includes("web"))
    return { label: "Web search", icon: Globe };
  if (n.includes("portfolio") || n.includes("holding")) return { label: "Portfolio", icon: Briefcase };
  if (n.includes("resolve")) return { label: "Symbol lookup", icon: Search };
  return { label: n.replace(/_/g, " "), icon: Wrench };
}

function pretty(raw: unknown): string {
  if (typeof raw !== "string") return JSON.stringify(raw, null, 2);
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}

function StatusIcon({ status }: { status: ToolBlock["status"] }) {
  if (status === "running") return <Loader size={14} />;
  if (status === "failed")
    return (
      <ThemeIcon size={18} radius="xl" color="red" variant="light">
        <AlertCircle size={12} />
      </ThemeIcon>
    );
  return (
    <ThemeIcon size={18} radius="xl" color="teal" variant="light">
      <Check size={12} />
    </ThemeIcon>
  );
}

/** A run of tool calls: one collapsible row per call with its input and output. */
export function ToolCalls({ blocks }: { blocks: ToolBlock[] }) {
  return (
    <Accordion
      variant="separated"
      radius="md"
      chevronPosition="right"
      multiple
      styles={{ content: { padding: 0 } }}
    >
      {blocks.map((b, i) => {
        const { label, icon: Icon } = toolMeta(b.name);
        return (
          <Accordion.Item key={i} value={String(i)}>
            <Accordion.Control icon={<Icon size={16} />} py={6}>
              <Group gap="sm" wrap="nowrap" justify="space-between" pr="xs">
                <Group gap="xs" wrap="nowrap" style={{ minWidth: 0 }}>
                  <Text size="sm" fw={500} tt="capitalize">
                    {label}
                  </Text>
                  {b.summary && (
                    <Text size="xs" c="dimmed" truncate>
                      {b.summary}
                    </Text>
                  )}
                </Group>
                <StatusIcon status={b.status} />
              </Group>
            </Accordion.Control>
            <Accordion.Panel>
              <Tabs defaultValue="output" px="sm" pb="sm">
                <Tabs.List>
                  <Tabs.Tab value="output">Output</Tabs.Tab>
                  <Tabs.Tab value="input">Input</Tabs.Tab>
                </Tabs.List>
                <Tabs.Panel value="output" pt="xs">
                  <ScrollArea.Autosize mah={320}>
                    <Code block>{b.output !== undefined ? pretty(b.output) : "No output recorded."}</Code>
                  </ScrollArea.Autosize>
                </Tabs.Panel>
                <Tabs.Panel value="input" pt="xs">
                  <Code block>{pretty(b.input)}</Code>
                </Tabs.Panel>
              </Tabs>
            </Accordion.Panel>
          </Accordion.Item>
        );
      })}
      {blocks.length > 1 && (
        <Badge variant="transparent" color="gray" size="xs" mt={4}>
          {blocks.length} tool calls
        </Badge>
      )}
    </Accordion>
  );
}
