import { ActionIcon, Anchor, Chip, Group, Kbd, Paper, Select, Stack, Text } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { type Editor, Extension, mergeAttributes, type Range } from "@tiptap/core";
import Document from "@tiptap/extension-document";
import HardBreak from "@tiptap/extension-hard-break";
import MentionExtension, { type MentionNodeAttrs } from "@tiptap/extension-mention";
import Paragraph from "@tiptap/extension-paragraph";
import TextNode from "@tiptap/extension-text";
import { Placeholder } from "@tiptap/extensions";
import { PluginKey } from "@tiptap/pm/state";
import { EditorContent, useEditor } from "@tiptap/react";
import type { SuggestionKeyDownProps, SuggestionOptions, SuggestionProps } from "@tiptap/suggestion";
import { ArrowUp, Square } from "lucide-react";
import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, call } from "../../api/client";
import {
  keys,
  useArtifacts,
  useModels,
  usePortfolio,
  useResearchMutations,
  useWatchlists,
} from "../../api/queries";
import type { Artifact, Watchlist } from "../../api/types";
import { decodeChoice, encodeChoice, modelOptions, useModelChoice, validChoice } from "../../lib/modelChoice";
import { queryClient } from "../../queryClient";
import { COMMANDS, LENSES, type Lens, researchTarget } from "./commands";
import classes from "./Composer.module.css";
import {
  type Mention,
  placeholderFor,
  serializeDoc,
  type Suggestion,
  textDoc,
  toTokenAttrs,
  type TokenAttrs,
  tokenText,
  TRIGGER,
} from "./mentions";

interface Props {
  onSubmit: (message: string, mentions: Mention[], lenses: Lens[]) => void;
  onStop?: () => void;
  streaming?: boolean;
  busy?: boolean;
  initialValue?: string;
  placeholder?: string;
  autoFocus?: boolean;
}

interface MenuState {
  items: Suggestion[];
  active: number;
  pick: (s: Suggestion) => void;
}

const MENU_SIZE = 8;

/** Watchlists and artifacts for the "@" menu, read from what the app already loaded. */
function atItems(query: string, watchlists: Watchlist[], artifacts: Artifact[]): Suggestion[] {
  const q = query.toLowerCase();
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
    .slice(0, MENU_SIZE);
}

async function tickerItems(query: string): Promise<Suggestion[]> {
  if (!query.trim()) return [];
  const stocks = await queryClient.fetchQuery({
    queryKey: keys.stockSearch(query),
    queryFn: () => call(api.GET("/api/v1/search/stocks", { params: { query: { q: query } } })),
    staleTime: 5 * 60_000,
  });
  return stocks.slice(0, MENU_SIZE).map((s) => ({
    type: "ticker" as const,
    id: s.symbol,
    label: s.symbol,
    token: s.symbol,
    hint: s.name,
  }));
}

function commandItems(query: string): Suggestion[] {
  return COMMANDS.filter((c) => c.id.includes(query.toLowerCase())).map((c) => ({
    type: "command" as const,
    id: c.id,
    label: c.id,
    token: c.id,
    hint: c.description,
  }));
}

interface Bridge {
  watchlists: Watchlist[];
  artifacts: Artifact[];
  placeholder: string;
  streaming: boolean;
  menu: MenuState | null;
  showMenu: (next: MenuState | null) => void;
  submit: () => void;
  stop: () => void;
}

// The menu's items are Suggestions; the node stores them as TokenAttrs.
type TokenSuggestion = Omit<SuggestionOptions<Suggestion, MentionNodeAttrs>, "editor">;

function tokenSuggestion(
  char: "/" | "$" | "@",
  items: TokenSuggestion["items"],
  bridge: RefObject<Bridge>,
): TokenSuggestion {
  return {
    char,
    pluginKey: new PluginKey(`token-${char}`),
    items,
    // A command only routes when it opens the message.
    ...(char === "/" ? { allow: ({ range }: { range: Range }) => range.from === 1 } : {}),
    ...(char === "$" ? { debounce: 150 } : {}),
    command: ({ editor, range, props }: { editor: Editor; range: Range; props: MentionNodeAttrs }) => {
      editor
        .chain()
        .focus()
        .insertContentAt(range, [
          { type: "mention", attrs: toTokenAttrs(props as unknown as Suggestion) },
          { type: "text", text: " " },
        ])
        .run();
    },
    render: () => {
      const open = (p: SuggestionProps<Suggestion, MentionNodeAttrs>) =>
        bridge.current.showMenu(
          p.items.length
            ? { items: p.items, active: 0, pick: (s) => p.command(s as unknown as MentionNodeAttrs) }
            : null,
        );
      return {
        onStart: open,
        onUpdate: open,
        onExit: () => bridge.current.showMenu(null),
        onKeyDown: ({ event }: SuggestionKeyDownProps) => {
          const m = bridge.current.menu;
          if (!m) return false;
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            const step = event.key === "ArrowDown" ? 1 : -1;
            bridge.current.showMenu({ ...m, active: (m.active + step + m.items.length) % m.items.length });
            return true;
          }
          if (event.key === "Enter" || event.key === "Tab") {
            m.pick(m.items[m.active]);
            return true;
          }
          if (event.key === "Escape") {
            bridge.current.showMenu(null);
            return true;
          }
          return false;
        },
      };
    },
  };
}

function composerExtensions(bridge: RefObject<Bridge>) {
  return [
    Document,
    Paragraph,
    TextNode,
    HardBreak,
    Placeholder.configure({ placeholder: () => bridge.current.placeholder }),
    MentionExtension.extend({
      addAttributes() {
        return {
          ...this.parent?.(),
          token: { default: null, rendered: false },
          kind: {
            default: null,
            parseHTML: (el: HTMLElement) => el.getAttribute("data-kind"),
            renderHTML: (attrs: Record<string, unknown>) => ({ "data-kind": attrs.kind }),
          },
        };
      },
    }).configure({
      deleteTriggerWithBackspace: true,
      HTMLAttributes: { class: classes.token },
      renderText: ({ node }) => tokenText(node.attrs as TokenAttrs),
      renderHTML: ({ options, node }) => {
        const attrs = node.attrs as TokenAttrs;
        return ["span", mergeAttributes(options.HTMLAttributes), `${TRIGGER[attrs.kind]}${attrs.label}`];
      },
      suggestions: [
        tokenSuggestion("/", ({ query }) => commandItems(query), bridge),
        tokenSuggestion("$", ({ query }) => tickerItems(query), bridge),
        tokenSuggestion(
          "@",
          ({ query }) => atItems(query, bridge.current.watchlists, bridge.current.artifacts),
          bridge,
        ),
      ],
    }),
    Extension.create({
      name: "composerKeys",
      addKeyboardShortcuts() {
        return {
          Enter: () => {
            bridge.current.submit();
            return true;
          },
          Escape: () => {
            if (!bridge.current.streaming) return false;
            bridge.current.stop();
            return true;
          },
        };
      },
    }),
  ];
}

/**
 * The chat composer: a single-line TipTap editor where commands, tickers and
 * @ mentions are atomic tokens. Sending serializes the document back to the
 * plain message string the backend parses ("/compare $TCS $INFY").
 */
export function Composer({
  onSubmit,
  onStop,
  streaming,
  busy,
  initialValue = "",
  placeholder,
  autoFocus,
}: Props) {
  const navigate = useNavigate();
  const [menu, setMenu] = useState<MenuState | null>(null);
  const [lenses, setLenses] = useState<Lens[]>([]);
  const [empty, setEmpty] = useState(!initialValue.trim());

  const { data: catalog } = useModels();
  const [choice, setChoice] = useModelChoice();
  const current = validChoice(choice, catalog);
  const { data: watchlists = [] } = useWatchlists();
  const { data: artifacts = [] } = useArtifacts();
  const { data: portfolio } = usePortfolio();
  const research = useResearchMutations().trigger;

  const placeholderText = placeholder ?? placeholderFor(portfolio?.holdings);
  // The editor is configured once; the bridge gives its callbacks the latest values.
  const bridge = useRef<Bridge>({
    watchlists: [],
    artifacts: [],
    placeholder: placeholderText,
    streaming: false,
    menu: null,
    showMenu: () => {},
    submit: () => {},
    stop: () => {},
  });
  // TipTap reads the bridge only from its own event handlers, never during render.
  // eslint-disable-next-line react-hooks/refs
  const [extensions] = useState(() => composerExtensions(bridge));

  const editor = useEditor({
    immediatelyRender: true,
    autofocus: autoFocus ? "end" : false,
    content: textDoc(initialValue),
    editorProps: { attributes: { "aria-label": "Message", role: "textbox", "aria-multiline": "true" } },
    onUpdate: ({ editor: e }) => setEmpty(e.isEmpty),
    extensions,
  });

  function showMenu(next: MenuState | null) {
    bridge.current.menu = next;
    setMenu(next);
  }

  function startResearch(mentions: Mention[]) {
    const target = researchTarget(mentions, watchlists);
    if ("error" in target) {
      notifications.show({ color: "orange", title: "Research not started", message: target.error });
      return false;
    }
    research.mutate(target.watchlistId, {
      onSuccess: ({ run_id }) =>
        notifications.show({
          color: "teal",
          title: "Research run started",
          message: (
            <Anchor
              href={`/research/${run_id}`}
              size="sm"
              onClick={(e) => {
                e.preventDefault();
                navigate(`/research/${run_id}`);
              }}
            >
              Open run {run_id}
            </Anchor>
          ),
        }),
    });
    return true;
  }

  function submit() {
    if (!editor || busy || bridge.current.menu) return;
    const { message, mentions } = serializeDoc(editor.getJSON());
    if (!message) return;
    if (/^\/research(\s|$)/.test(message)) {
      if (!startResearch(mentions)) return;
    } else {
      onSubmit(message, mentions, lenses);
    }
    editor.commands.clearContent(true);
  }

  useLayoutEffect(() => {
    Object.assign(bridge.current, {
      watchlists,
      artifacts,
      streaming: !!streaming,
      showMenu,
      submit,
      stop: () => onStop?.(),
    });
  });

  // Placeholder text depends on loaded data; nudge the editor to redraw it.
  useEffect(() => {
    bridge.current.placeholder = placeholderText;
    if (editor && !editor.isDestroyed) editor.view.dispatch(editor.state.tr.setMeta("placeholder", true));
  }, [editor, placeholderText]);

  return (
    <Paper withBorder p="sm" radius="lg" shadow="xs" pos="relative">
      {menu && (
        <Paper withBorder shadow="md" radius="md" className={classes.menu}>
          <Stack gap={0} role="listbox" aria-label="Suggestions">
            {menu.items.map((s, i) => (
              <Group
                key={`${s.type}:${s.id}`}
                role="option"
                aria-selected={i === menu.active}
                className={classes.option}
                gap="sm"
                wrap="nowrap"
                px="sm"
                py={6}
                onMouseEnter={() => showMenu({ ...menu, active: i })}
                onMouseDown={(e) => {
                  e.preventDefault();
                  menu.pick(s);
                }}
              >
                <span className={classes.token} data-kind={s.type}>
                  {TRIGGER[s.type]}
                  {s.label}
                </span>
                {s.hint && (
                  <Text size="xs" c="dimmed" truncate>
                    {s.hint}
                  </Text>
                )}
              </Group>
            ))}
          </Stack>
        </Paper>
      )}

      <EditorContent editor={editor} className={classes.editor} />

      <Group justify="space-between" mt={6} wrap="nowrap" align="flex-end">
        <Group gap={6} wrap="wrap">
          <Select
            size="xs"
            w={200}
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
          <Chip.Group multiple value={lenses} onChange={(v) => setLenses(v as Lens[])}>
            <Group gap={4} wrap="wrap" aria-label="Analysis lenses" role="group">
              {LENSES.map((l) => (
                <Chip key={l.id} value={l.id} size="xs" variant="light" radius="sm">
                  {l.label}
                </Chip>
              ))}
            </Group>
          </Chip.Group>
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
              disabled={empty || busy}
              loading={busy || research.isPending}
            >
              <ArrowUp size={18} />
            </ActionIcon>
          )}
        </Group>
      </Group>
    </Paper>
  );
}
