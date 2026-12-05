import {
  ActionIcon,
  Badge,
  Button,
  Card,
  Container,
  Group,
  Menu,
  Modal,
  ScrollArea,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { modals } from "@mantine/modals";
import { MoreHorizontal, Pencil, Search, Trash2, Upload } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useArtifactMutations, useArtifacts } from "../../api/queries";
import type { Artifact } from "../../api/types";
import { Markdown } from "../../components/Markdown";
import { QueryState } from "../../components/QueryState";
import { formatDate } from "../../lib/format";
import { artifactKind, groupByDay } from "./library";

const CATEGORIES = [
  { label: "All", value: "all" },
  { label: "Research", value: "research" },
  { label: "Chat", value: "chat_create" },
  { label: "Uploads", value: "user_upload" },
];

function UploadModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const { create } = useArtifactMutations();
  const [title, setTitle] = useState("");
  const [type, setType] = useState("report");
  const [content, setContent] = useState("");
  return (
    <Modal opened={opened} onClose={onClose} title="Add a document" size="lg" centered>
      <Stack>
        <TextInput label="Title" value={title} onChange={(e) => setTitle(e.currentTarget.value)} required />
        <Select
          label="Type"
          data={["report", "data", "transcript", "chart"]}
          value={type}
          onChange={(v) => setType(v ?? "report")}
          allowDeselect={false}
        />
        <Textarea
          label="Content (Markdown)"
          minRows={10}
          autosize
          maxRows={20}
          value={content}
          onChange={(e) => setContent(e.currentTarget.value)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!title.trim() || !content.trim()}
            loading={create.isPending}
            onClick={() =>
              create.mutate(
                { title: title.trim(), content_markdown: content, type },
                {
                  onSuccess: () => {
                    setTitle("");
                    setContent("");
                    onClose();
                  },
                },
              )
            }
          >
            Save
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

export default function LibraryPage() {
  const { data, isLoading, error, refetch } = useArtifacts();
  const { rename, remove } = useArtifactMutations();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [category, setCategory] = useState("all");
  const [open, setOpen] = useState<Artifact | null>(null);
  const [uploadOpen, upload] = useDisclosure(false);

  const groups = useMemo(() => {
    const q = query.toLowerCase();
    const filtered = (data ?? []).filter(
      (a) =>
        (category === "all" || a.source_type === category) &&
        (!q || a.title.toLowerCase().includes(q) || a.content_markdown.toLowerCase().includes(q)),
    );
    return groupByDay(filtered);
  }, [data, query, category]);

  function promptRename(a: Artifact) {
    let value = a.title;
    modals.openConfirmModal({
      title: "Rename",
      children: (
        <TextInput data-autofocus defaultValue={a.title} onChange={(e) => (value = e.currentTarget.value)} />
      ),
      labels: { confirm: "Save", cancel: "Cancel" },
      onConfirm: () => value.trim() && value !== a.title && rename.mutate({ id: a.id, title: value.trim() }),
    });
  }

  function confirmDelete(a: Artifact) {
    modals.openConfirmModal({
      title: `Delete "${a.title}"?`,
      labels: { confirm: "Delete", cancel: "Cancel" },
      confirmProps: { color: "red" },
      onConfirm: () => remove.mutate(a.id),
    });
  }

  return (
    <ScrollArea style={{ flex: 1 }}>
      <Container size="xl" py="lg">
        <Group justify="space-between" mb="md">
          <Title order={2}>Library</Title>
          <Button leftSection={<Upload size={16} />} variant="light" onClick={upload.open}>
            Add document
          </Button>
        </Group>
        <Group mb="lg" gap="md" wrap="wrap">
          <TextInput
            leftSection={<Search size={16} />}
            placeholder="Search titles and content"
            aria-label="Search the library"
            value={query}
            onChange={(e) =>
              setParams(e.currentTarget.value ? { q: e.currentTarget.value } : {}, { replace: true })
            }
            w={320}
          />
          <SegmentedControl data={CATEGORIES} value={category} onChange={setCategory} />
        </Group>

        <QueryState isLoading={isLoading} error={error} onRetry={() => refetch()}>
          {groups.length === 0 && <Text c="dimmed">Nothing here yet.</Text>}
          <Stack gap="xl">
            {groups.map((g) => (
              <div key={g.key}>
                <Text size="xs" fw={600} c="dimmed" tt="uppercase" mb="sm">
                  {g.label}
                </Text>
                <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
                  {g.items.map((a) => (
                    <Card key={a.id} style={{ cursor: "pointer" }} onClick={() => setOpen(a)}>
                      <Group justify="space-between" wrap="nowrap" mb={6}>
                        <Badge variant="light" size="sm">
                          {artifactKind(a)}
                        </Badge>
                        <Menu position="bottom-end" withinPortal>
                          <Menu.Target>
                            <ActionIcon
                              variant="subtle"
                              color="gray"
                              size="sm"
                              aria-label="Document actions"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <MoreHorizontal size={14} />
                            </ActionIcon>
                          </Menu.Target>
                          <Menu.Dropdown onClick={(e) => e.stopPropagation()}>
                            <Menu.Item leftSection={<Pencil size={14} />} onClick={() => promptRename(a)}>
                              Rename
                            </Menu.Item>
                            <Menu.Item
                              color="red"
                              leftSection={<Trash2 size={14} />}
                              onClick={() => confirmDelete(a)}
                            >
                              Delete
                            </Menu.Item>
                          </Menu.Dropdown>
                        </Menu>
                      </Group>
                      <Text fw={600} lineClamp={2}>
                        {a.title}
                      </Text>
                      <Text size="sm" c="dimmed" lineClamp={3} mt={4}>
                        {a.content_markdown.replace(/[#*_>`|-]/g, " ").slice(0, 240)}
                      </Text>
                    </Card>
                  ))}
                </SimpleGrid>
              </div>
            ))}
          </Stack>
        </QueryState>
      </Container>

      <Modal
        opened={!!open}
        onClose={() => setOpen(null)}
        size="xl"
        title={<Text fw={700}>{open?.title}</Text>}
      >
        {open && (
          <Stack>
            <Group gap="xs">
              <Badge variant="light">{artifactKind(open)}</Badge>
              <Text size="xs" c="dimmed">
                {formatDate(open.created_at)}
              </Text>
            </Group>
            <Markdown content={open.content_markdown} />
          </Stack>
        )}
      </Modal>
      <UploadModal opened={uploadOpen} onClose={upload.close} />
    </ScrollArea>
  );
}
