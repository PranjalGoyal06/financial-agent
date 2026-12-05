import {
  ActionIcon,
  Badge,
  Button,
  Grid,
  Group,
  Menu,
  NavLink,
  Paper,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { modals } from "@mantine/modals";
import { MoreHorizontal, Pencil, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";

import { useWatchlistItems, useWatchlistMutations, useWatchlists } from "../../api/queries";
import type { Watchlist } from "../../api/types";
import { QueryState } from "../../components/QueryState";
import { StockSearch } from "../../components/StockSearch";

function promptName(title: string, initial: string, onSave: (name: string) => void) {
  let value = initial;
  modals.openConfirmModal({
    title,
    children: (
      <TextInput
        data-autofocus
        label="Name"
        defaultValue={initial}
        onChange={(e) => {
          value = e.currentTarget.value;
        }}
      />
    ),
    labels: { confirm: "Save", cancel: "Cancel" },
    onConfirm: () => value.trim() && onSave(value.trim()),
  });
}

export function WatchlistsTab() {
  const lists = useWatchlists();
  const m = useWatchlistMutations();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected: Watchlist | undefined = lists.data?.find((w) => w.id === selectedId) ?? lists.data?.[0];
  const items = useWatchlistItems(selected?.id ?? null);

  return (
    <QueryState isLoading={lists.isLoading} error={lists.error} onRetry={() => lists.refetch()}>
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Paper withBorder p="sm">
            <Group justify="space-between" mb="xs">
              <Title order={5}>Watchlists</Title>
              <Button
                size="xs"
                variant="light"
                leftSection={<Plus size={14} />}
                onClick={() =>
                  promptName("New watchlist", "", (name) =>
                    m.create.mutate(name, { onSuccess: (w) => setSelectedId(w.id) }),
                  )
                }
              >
                New
              </Button>
            </Group>
            <Stack gap={2}>
              {(lists.data ?? []).map((w) => (
                <Group key={w.id} gap={0} wrap="nowrap">
                  <NavLink
                    label={w.name}
                    active={w.id === selected?.id}
                    onClick={() => setSelectedId(w.id)}
                    rightSection={
                      w.type !== "custom" ? (
                        <Badge size="xs" variant="outline">
                          {w.type}
                        </Badge>
                      ) : null
                    }
                    style={{ borderRadius: 6, flex: 1 }}
                  />
                  <Menu position="bottom-end" withinPortal>
                    <Menu.Target>
                      <ActionIcon
                        variant="subtle"
                        color="gray"
                        size="sm"
                        aria-label={`Actions for ${w.name}`}
                      >
                        <MoreHorizontal size={14} />
                      </ActionIcon>
                    </Menu.Target>
                    <Menu.Dropdown>
                      <Menu.Item
                        leftSection={<Pencil size={14} />}
                        onClick={() =>
                          promptName("Rename watchlist", w.name, (name) =>
                            m.rename.mutate({ id: w.id, name }),
                          )
                        }
                      >
                        Rename
                      </Menu.Item>
                      <Menu.Item
                        color="red"
                        leftSection={<Trash2 size={14} />}
                        onClick={() =>
                          modals.openConfirmModal({
                            title: `Delete "${w.name}"?`,
                            labels: { confirm: "Delete", cancel: "Cancel" },
                            confirmProps: { color: "red" },
                            onConfirm: () => m.remove.mutate(w.id, { onSuccess: () => setSelectedId(null) }),
                          })
                        }
                      >
                        Delete
                      </Menu.Item>
                    </Menu.Dropdown>
                  </Menu>
                </Group>
              ))}
              {lists.data?.length === 0 && (
                <Text size="sm" c="dimmed">
                  No watchlists yet.
                </Text>
              )}
            </Stack>
          </Paper>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          {selected && (
            <Paper withBorder p="md">
              <Group justify="space-between" mb="md" wrap="wrap">
                <Title order={4}>{selected.name}</Title>
                <StockSearch
                  placeholder="Add a stock"
                  w={260}
                  onSelect={(s) =>
                    m.addItem.mutate(
                      { id: selected.id, ticker: s.symbol },
                      { onSuccess: () => items.refetch() },
                    )
                  }
                />
              </Group>
              <QueryState isLoading={items.isLoading} error={items.error} onRetry={() => items.refetch()}>
                <Group gap="xs">
                  {(items.data ?? []).map((t) => (
                    <Badge
                      key={t}
                      size="lg"
                      variant="light"
                      rightSection={
                        <ActionIcon
                          size="xs"
                          variant="transparent"
                          aria-label={`Remove ${t}`}
                          onClick={() =>
                            m.removeItem.mutate(
                              { id: selected.id, ticker: t },
                              { onSuccess: () => items.refetch() },
                            )
                          }
                        >
                          <X size={12} />
                        </ActionIcon>
                      }
                    >
                      {t}
                    </Badge>
                  ))}
                  {items.data?.length === 0 && (
                    <Text size="sm" c="dimmed">
                      No stocks in this list yet.
                    </Text>
                  )}
                </Group>
              </QueryState>
            </Paper>
          )}
        </Grid.Col>
      </Grid>
    </QueryState>
  );
}
