import { ActionIcon, Button, Group, Menu, NavLink, ScrollArea, Stack, Text, TextInput } from "@mantine/core";
import { modals } from "@mantine/modals";
import { MessageSquare, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useChatSessions, useDeleteSession, useRenameSession } from "../../api/queries";
import { relativeTime } from "../../lib/format";

export function SessionList() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const { data, isLoading } = useChatSessions();
  const rename = useRenameSession();
  const remove = useDeleteSession();
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);

  const sessions = data?.sessions ?? [];

  function confirmDelete(id: string, title: string) {
    modals.openConfirmModal({
      title: "Delete this chat?",
      children: <Text size="sm">"{title}" and its messages will be deleted.</Text>,
      labels: { confirm: "Delete", cancel: "Cancel" },
      confirmProps: { color: "red" },
      onConfirm: () =>
        remove.mutate(id, {
          onSuccess: () => {
            if (id === sessionId) navigate("/chat");
          },
        }),
    });
  }

  return (
    <Stack gap="xs" p="sm" style={{ flex: 1, minHeight: 0 }}>
      <Button component={Link} to="/chat" leftSection={<Plus size={16} />} variant="light" fullWidth>
        New chat
      </Button>
      <Text size="xs" fw={600} c="dimmed" tt="uppercase" mt="xs" px={4}>
        Recent
      </Text>
      <ScrollArea style={{ flex: 1 }} offsetScrollbars>
        {isLoading && (
          <Text size="sm" c="dimmed" px={4}>
            Loading…
          </Text>
        )}
        {!isLoading && sessions.length === 0 && (
          <Text size="sm" c="dimmed" px={4}>
            No chats yet
          </Text>
        )}
        <Stack gap={2}>
          {sessions.map((s) =>
            editing?.id === s.id ? (
              <TextInput
                key={s.id}
                size="xs"
                autoFocus
                aria-label="Chat title"
                value={editing.title}
                onChange={(e) => setEditing({ id: s.id, title: e.currentTarget.value })}
                onBlur={() => setEditing(null)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setEditing(null);
                  if (e.key === "Enter" && editing.title.trim()) {
                    rename.mutate({ id: s.id, title: editing.title.trim() });
                    setEditing(null);
                  }
                }}
              />
            ) : (
              <Group key={s.id} gap={0} wrap="nowrap">
                <NavLink
                  component={Link}
                  to={`/chat/${s.id}`}
                  active={s.id === sessionId}
                  leftSection={<MessageSquare size={14} />}
                  label={
                    <Text size="sm" truncate>
                      {s.title || "New chat"}
                    </Text>
                  }
                  description={relativeTime(s.updated_at)}
                  style={{ borderRadius: 6, flex: 1, minWidth: 0 }}
                />
                <Menu position="bottom-end" withinPortal>
                  <Menu.Target>
                    <ActionIcon variant="subtle" color="gray" size="sm" aria-label="Chat actions">
                      <MoreHorizontal size={14} />
                    </ActionIcon>
                  </Menu.Target>
                  <Menu.Dropdown>
                    <Menu.Item
                      leftSection={<Pencil size={14} />}
                      onClick={() => setEditing({ id: s.id, title: s.title })}
                    >
                      Rename
                    </Menu.Item>
                    <Menu.Item
                      color="red"
                      leftSection={<Trash2 size={14} />}
                      onClick={() => confirmDelete(s.id, s.title)}
                    >
                      Delete
                    </Menu.Item>
                  </Menu.Dropdown>
                </Menu>
              </Group>
            ),
          )}
        </Stack>
      </ScrollArea>
    </Stack>
  );
}
