import {
  ActionIcon,
  Box,
  Button,
  Group,
  Kbd,
  Menu,
  NavLink,
  ScrollArea,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useDebouncedValue, useHotkeys, useOs } from "@mantine/hooks";
import { modals } from "@mantine/modals";
import {
  Archive,
  ArchiveRestore,
  MessageSquare,
  MoreHorizontal,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useChatSessions, useDeleteSession, useUpdateSession } from "../../api/queries";
import type { ChatSession } from "../../api/types";
import { relativeTime } from "../../lib/format";
import { groupSessions } from "./sessionGroups";

type View = "chats" | "archived";

export function SessionList() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const os = useOs();
  const mod = os === "macos" || os === "ios" ? "⌘" : "Ctrl";
  const [view, setView] = useState<View>("chats");
  const [search, setSearch] = useState("");
  const [q] = useDebouncedValue(search.trim(), 200);
  const { data, isLoading } = useChatSessions({ q, archived: view === "archived" });
  const update = useUpdateSession();
  const remove = useDeleteSession();
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  // Global to the chat area, and active while typing in the composer too.
  useHotkeys(
    [
      ["mod+K", () => searchRef.current?.focus()],
      ["mod+shift+O", () => navigate("/chat")],
    ],
    [],
    true,
  );

  const sessions = data?.sessions ?? [];
  const groups = view === "archived" ? [{ label: "Archived", sessions }] : groupSessions(sessions);

  function confirmDelete(id: string, title: string) {
    modals.openConfirmModal({
      title: "Delete this chat?",
      children: <Text size="sm">"{title}" and its messages will be deleted. This cannot be undone.</Text>,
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

  function saveTitle() {
    if (editing && editing.title.trim()) update.mutate({ id: editing.id, title: editing.title.trim() });
    setEditing(null);
  }

  function row(s: ChatSession) {
    if (editing?.id === s.id) {
      return (
        <TextInput
          key={s.id}
          size="xs"
          autoFocus
          aria-label="Chat title"
          value={editing.title}
          onChange={(e) => setEditing({ id: s.id, title: e.currentTarget.value })}
          onBlur={saveTitle}
          onKeyDown={(e) => {
            if (e.key === "Escape") setEditing(null);
            if (e.key === "Enter") saveTitle();
          }}
        />
      );
    }
    return (
      <Group key={s.id} gap={0} wrap="nowrap">
        <NavLink
          component={Link}
          to={`/chat/${s.id}`}
          active={s.id === sessionId}
          leftSection={s.pinned ? <Pin size={14} /> : <MessageSquare size={14} />}
          label={
            <Text size="sm" truncate>
              {s.title || "New chat"}
            </Text>
          }
          description={relativeTime(s.updated_at)}
          onDoubleClick={() => setEditing({ id: s.id, title: s.title })}
          style={{ borderRadius: 6, flex: 1, minWidth: 0 }}
        />
        <Menu position="bottom-end" withinPortal>
          <Menu.Target>
            <ActionIcon variant="subtle" color="gray" size="sm" aria-label={`Actions for ${s.title}`}>
              <MoreHorizontal size={14} />
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            {!s.archived && (
              <Menu.Item
                leftSection={s.pinned ? <PinOff size={14} /> : <Pin size={14} />}
                onClick={() => update.mutate({ id: s.id, pinned: !s.pinned })}
              >
                {s.pinned ? "Unpin" : "Pin"}
              </Menu.Item>
            )}
            <Menu.Item
              leftSection={<Pencil size={14} />}
              onClick={() => setEditing({ id: s.id, title: s.title })}
            >
              Rename
            </Menu.Item>
            <Menu.Item
              leftSection={s.archived ? <ArchiveRestore size={14} /> : <Archive size={14} />}
              onClick={() => update.mutate({ id: s.id, archived: !s.archived })}
            >
              {s.archived ? "Unarchive" : "Archive"}
            </Menu.Item>
            <Menu.Divider />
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
    );
  }

  return (
    <Stack gap="xs" p="sm" style={{ flex: 1, minHeight: 0 }}>
      <Button
        component={Link}
        to="/chat"
        leftSection={<Plus size={16} />}
        rightSection={
          <Text size="xs" c="dimmed" visibleFrom="lg">
            {mod}⇧O
          </Text>
        }
        justify="space-between"
        variant="light"
        fullWidth
      >
        New chat
      </Button>
      <TextInput
        ref={searchRef}
        size="xs"
        placeholder="Search chats"
        aria-label="Search chats"
        leftSection={<Search size={14} />}
        rightSection={search ? undefined : <Kbd size="xs">{mod}K</Kbd>}
        rightSectionWidth={44}
        value={search}
        onChange={(e) => setSearch(e.currentTarget.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setSearch("");
            e.currentTarget.blur();
          }
        }}
      />
      <SegmentedControl
        size="xs"
        fullWidth
        value={view}
        onChange={(v) => setView(v as View)}
        data={[
          { value: "chats", label: "Chats" },
          { value: "archived", label: "Archived" },
        ]}
      />
      <ScrollArea style={{ flex: 1 }} offsetScrollbars>
        {isLoading && (
          <Text size="sm" c="dimmed" px={4}>
            Loading…
          </Text>
        )}
        {!isLoading && sessions.length === 0 && (
          <Text size="sm" c="dimmed" px={4}>
            {q ? "No chats match" : view === "archived" ? "No archived chats" : "No chats yet"}
          </Text>
        )}
        <Stack gap="sm">
          {groups.map((g) => (
            <Box key={g.label}>
              <Text size="xs" fw={600} c="dimmed" tt="uppercase" px={4} mb={2}>
                {g.label}
              </Text>
              <Stack gap={2}>{g.sessions.map(row)}</Stack>
            </Box>
          ))}
        </Stack>
      </ScrollArea>
    </Stack>
  );
}
