import { ActionIcon, Badge, Group, Kbd, Paper, Popover, Select, Stack, Text, Textarea } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { ArrowUp, Square } from "lucide-react";
import { type KeyboardEvent, useMemo, useRef, useState } from "react";

import { useArtifacts, useModels, useStockSearch, useWatchlists } from "../../api/queries";
import { decodeChoice, encodeChoice, modelOptions, useModelChoice, validChoice } from "../../lib/modelChoice";
import { COMMANDS } from "./commands";
import { findTrigger, type Mention, type Suggestion, type Trigger } from "./mentions";

interface Props {
  onSubmit: (message: string, mentions: Mention[]) => void;
  onStop?: () => void;
  streaming?: boolean;
  busy?: boolean;
  initialValue?: string;
  placeholder?: string;
  autoFocus?: boolean;
}

export function Composer({
  onSubmit,
  onStop,
  streaming,
  busy,
  initialValue = "",
  placeholder,
  autoFocus,
}: Props) {
  const [value, setValue] = useState(initialValue);
  const [trigger, setTrigger] = useState<Trigger>(null);
  const [active, setActive] = useState(0);
  const [mentions, setMentions] = useState<Map<string, Mention>>(new Map());
  const ref = useRef<HTMLTextAreaElement>(null);

  const { data: catalog } = useModels();
  const [choice, setChoice] = useModelChoice();
  const current = validChoice(choice, catalog);

  const [tickerQuery] = useDebouncedValue(trigger?.char === "$" ? trigger.query : "", 150);
  const { data: stocks = [] } = useStockSearch(tickerQuery);
  const { data: watchlists = [] } = useWatchlists();
  const { data: artifacts = [] } = useArtifacts();

  const suggestions: Suggestion[] = useMemo(() => {
    if (!trigger) return [];
    const q = trigger.query.toLowerCase();
    if (trigger.char === "/") {
      return COMMANDS.filter((c) => c.id.includes(q)).map((c) => ({
        type: "command" as const,
        id: c.id,
        label: `/${c.id}`,
        token: c.id,
        hint: c.description,
      }));
    }
    if (trigger.char === "$") {
      return stocks.slice(0, 8).map((s) => ({
        type: "ticker" as const,
        id: s.symbol,
        label: s.symbol,
        token: s.symbol,
        hint: s.name,
      }));
    }
    const lists: Suggestion[] = watchlists.map((w) => ({
      type: "watchlist",
      id: w.slug,
      label: w.name,
      token: w.slug,
      hint: "Watchlist",
    }));
    const docs: Suggestion[] = artifacts.map((a) => ({
      type: "artifact",
      id: a.id,
      label: a.title,
      token: a.title.replace(/\s+/g, "_"),
      hint: "Artifact",
    }));
    return [...lists, ...docs]
      .filter((s) => s.token.toLowerCase().includes(q) || s.label.toLowerCase().includes(q))
      .slice(0, 8);
  }, [trigger, stocks, watchlists, artifacts]);

  const open = !!trigger && suggestions.length > 0;

  function insert(s: Suggestion) {
    if (!trigger || !ref.current) return;
    // The trigger was found at the cursor; replace exactly the typed "$que" span.
    const cursor = trigger.start + 1 + trigger.query.length;
    const text = `${trigger.char}${s.token}`;
    const next = `${value.slice(0, trigger.start)}${text} ${value.slice(cursor)}`;
    setValue(next);
    setMentions((prev) => new Map(prev).set(text, { type: s.type, id: s.id, label: s.label }));
    setTrigger(null);
    const pos = trigger.start + text.length + 1;
    requestAnimationFrame(() => {
      ref.current?.focus();
      ref.current?.setSelectionRange(pos, pos);
    });
  }

  function submit() {
    const message = value.trim();
    if (!message || busy) return;
    const used = [...mentions.entries()].filter(([text]) => message.includes(text)).map(([, m]) => m);
    onSubmit(message, used);
    setValue("");
    setMentions(new Map());
    setTrigger(null);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const step = e.key === "ArrowDown" ? 1 : -1;
        setActive((i) => (i + step + suggestions.length) % suggestions.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        insert(suggestions[Math.min(active, suggestions.length - 1)]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setTrigger(null);
        return;
      }
    }
    if (e.key === "Escape" && streaming) {
      e.preventDefault();
      onStop?.();
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  const used = [...mentions.entries()].filter(([text]) => value.includes(text));

  return (
    <Paper withBorder p="sm" radius="lg" shadow="xs">
      <Popover opened={open} position="top-start" width="target" shadow="md" offset={6}>
        <Popover.Target>
          <Textarea
            ref={ref}
            aria-label="Message"
            value={value}
            autoFocus={autoFocus}
            onChange={(e) => {
              const el = e.currentTarget;
              setValue(el.value);
              setTrigger(findTrigger(el.value, el.selectionStart));
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            onBlur={() => setTimeout(() => setTrigger(null), 120)}
            placeholder={
              placeholder ?? "Ask anything. Type / for commands, $ for stocks, @ for watchlists and artifacts"
            }
            autosize
            minRows={1}
            maxRows={8}
            variant="unstyled"
            px={4}
          />
        </Popover.Target>
        <Popover.Dropdown p={4}>
          <Stack gap={0} role="listbox">
            {suggestions.map((s, i) => (
              <Group
                key={`${s.type}:${s.id}`}
                role="option"
                aria-selected={i === active}
                gap="sm"
                wrap="nowrap"
                px="sm"
                py={6}
                style={{
                  borderRadius: 6,
                  cursor: "pointer",
                  background: i === active ? "var(--mantine-color-default-hover)" : undefined,
                }}
                onMouseDown={(e) => {
                  e.preventDefault();
                  insert(s);
                }}
              >
                <Text size="sm" fw={600} style={{ whiteSpace: "nowrap" }}>
                  {s.type === "command" ? s.label : s.type === "ticker" ? `$${s.label}` : s.label}
                </Text>
                {s.hint && (
                  <Text size="xs" c="dimmed" truncate>
                    {s.hint}
                  </Text>
                )}
              </Group>
            ))}
          </Stack>
        </Popover.Dropdown>
      </Popover>

      <Group justify="space-between" mt={6} wrap="nowrap">
        <Group gap={6} wrap="wrap">
          <Select
            size="xs"
            w={220}
            aria-label="Chat model"
            placeholder={
              catalog ? `Default (${catalog.routes.chat?.[0] ?? catalog.default_provider})` : "Loading models"
            }
            data={modelOptions(catalog)}
            value={current ? encodeChoice(current) : null}
            onChange={(v) => setChoice(decodeChoice(v))}
            clearable
            comboboxProps={{ withinPortal: true }}
          />
          {used.map(([text, m]) => (
            <Badge
              key={text}
              size="sm"
              variant="light"
              color={m.type === "ticker" ? "teal" : m.type === "command" ? "indigo" : "grape"}
            >
              {text}
            </Badge>
          ))}
        </Group>
        <Group gap={6} wrap="nowrap">
          {streaming && (
            <Text size="xs" c="dimmed" visibleFrom="sm">
              <Kbd size="xs">Esc</Kbd> to stop
            </Text>
          )}
          {streaming ? (
            <ActionIcon size="lg" radius="xl" variant="default" aria-label="Stop" onClick={onStop}>
              <Square size={14} fill="currentColor" />
            </ActionIcon>
          ) : (
            <ActionIcon
              size="lg"
              radius="xl"
              aria-label="Send"
              onClick={submit}
              disabled={!value.trim() || busy}
              loading={busy}
            >
              <ArrowUp size={18} />
            </ActionIcon>
          )}
        </Group>
      </Group>
    </Paper>
  );
}
