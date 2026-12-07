import { Box, Container, Group, Loader, ScrollArea, Stack, Text } from "@mantine/core";
import { useEffect, useMemo, useRef } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";

import { useChatSession } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { messagesFromHistory } from "../../lib/chatBlocks";
import type { Lens } from "./commands";
import { Composer } from "./Composer";
import type { Mention } from "./mentions";
import { AssistantBlocks, MessageView } from "./MessageList";
import { useChatStream } from "./useChatStream";

export default function ChatPage() {
  const { sessionId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const session = useChatSession(sessionId);
  const { send, stop, reset, streaming, pending, draft } = useChatStream(sessionId);
  const viewport = useRef<HTMLDivElement>(null);
  const autoSent = useRef<string | null>(null);

  // Switching sessions drops whatever was in flight for the previous one.
  useEffect(() => reset, [sessionId, reset]);

  // A message typed on the start screen is sent once the session page is up.
  useEffect(() => {
    const state = location.state as { initialMessage?: string; mentions?: Mention[]; lenses?: Lens[] } | null;
    if (!sessionId || !state?.initialMessage || autoSent.current === sessionId || !session.data) return;
    autoSent.current = sessionId;
    navigate(location.pathname, { replace: true, state: null });
    void send(state.initialMessage, state.mentions ?? [], state.lenses ?? []);
  }, [sessionId, location, navigate, send, session.data]);

  const history = useMemo(() => messagesFromHistory(session.data?.messages ?? []), [session.data]);
  const messages = [...history, ...pending];

  useEffect(() => {
    viewport.current?.scrollTo({ top: viewport.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, draft]);

  return (
    <Stack gap={0} style={{ flex: 1, minHeight: 0 }}>
      <ScrollArea style={{ flex: 1 }} viewportRef={viewport}>
        <Container size="md" py="lg">
          <QueryState isLoading={session.isLoading} error={session.error} onRetry={() => session.refetch()}>
            <Stack gap="lg">
              {messages.length === 0 && !streaming && (
                <Text c="dimmed" ta="center" mt="xl">
                  No messages yet.
                </Text>
              )}
              {messages.map((m) => (
                <MessageView key={m.id} message={m} />
              ))}
              {streaming && (
                <Group align="flex-start" wrap="nowrap" gap="sm">
                  <Loader size="xs" type="dots" mt={6} />
                  <Box style={{ flex: 1, minWidth: 0 }}>
                    {draft.length > 0 ? (
                      <AssistantBlocks blocks={draft} />
                    ) : (
                      <Text c="dimmed" size="sm">
                        Thinking…
                      </Text>
                    )}
                  </Box>
                </Group>
              )}
            </Stack>
          </QueryState>
        </Container>
      </ScrollArea>
      <Container size="md" w="100%" pb="md" pt="xs">
        <Composer
          onSubmit={(msg, mentions, lenses) => void send(msg, mentions, lenses)}
          onStop={stop}
          streaming={streaming}
          busy={streaming}
          placeholder={streaming ? "Wait for the reply, or press Esc to stop" : undefined}
        />
      </Container>
    </Stack>
  );
}
