import { Alert, Avatar, Box, Group, Paper, Stack } from "@mantine/core";
import { AlertCircle, Sparkles, User } from "lucide-react";
import { Fragment } from "react";

import { Markdown } from "../../components/Markdown";
import type { ContentBlock, ToolBlock, UiMessage } from "../../lib/chatBlocks";
import { CardView } from "./cards/CardView";
import { ToolCalls } from "./ToolCalls";

type Group_ = { kind: "tools"; items: ToolBlock[] } | { kind: "block"; block: ContentBlock };

/** Contiguous tool calls render as one group. */
function groupBlocks(blocks: ContentBlock[]): Group_[] {
  const out: Group_[] = [];
  for (const b of blocks) {
    const last = out[out.length - 1];
    if (b.type === "tool_call") {
      if (last?.kind === "tools") last.items.push(b);
      else out.push({ kind: "tools", items: [b] });
    } else out.push({ kind: "block", block: b });
  }
  return out;
}

export function AssistantBlocks({ blocks }: { blocks: ContentBlock[] }) {
  return (
    <Stack gap="sm" style={{ minWidth: 0, flex: 1 }}>
      {groupBlocks(blocks).map((g, i) => (
        <Fragment key={i}>
          {g.kind === "tools" ? (
            <ToolCalls blocks={g.items} />
          ) : g.block.type === "text" ? (
            <Markdown content={g.block.text} />
          ) : g.block.type === "card" ? (
            <CardView envelope={g.block.envelope} />
          ) : null}
        </Fragment>
      ))}
    </Stack>
  );
}

export function MessageView({ message }: { message: UiMessage }) {
  if (message.role === "user") {
    return (
      <Group justify="flex-end" align="flex-start" wrap="nowrap" gap="sm">
        <Paper px="md" py="xs" radius="lg" bg="var(--mantine-color-default-hover)" maw="80%">
          <Markdown content={message.text ?? ""} />
        </Paper>
        <Avatar size="sm" radius="xl">
          <User size={14} />
        </Avatar>
      </Group>
    );
  }
  if (message.role === "error") {
    return (
      <Alert color="red" icon={<AlertCircle size={16} />} title="The reply failed">
        {message.text}
      </Alert>
    );
  }
  return (
    <Group align="flex-start" wrap="nowrap" gap="sm">
      <Avatar size="sm" radius="xl" color="indigo" variant="filled">
        <Sparkles size={14} />
      </Avatar>
      <Box style={{ minWidth: 0, flex: 1 }}>
        <AssistantBlocks blocks={message.blocks ?? []} />
      </Box>
    </Group>
  );
}
