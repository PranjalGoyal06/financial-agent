import { Box, Container, Stack, Text, Title } from "@mantine/core";
import { useLocation, useNavigate } from "react-router-dom";

import { useCreateSession } from "../../api/queries";
import { Composer } from "./Composer";
import type { Lens } from "./commands";
import type { Mention } from "./mentions";

/** Start screen: the first message creates a session and is sent from the session page. */
export default function ChatHome() {
  const navigate = useNavigate();
  const location = useLocation();
  const create = useCreateSession();
  const prefill = (location.state as { prefill?: string } | null)?.prefill ?? "";

  function start(message: string, mentions: Mention[], lenses: Lens[]) {
    create.mutate(undefined, {
      onSuccess: (session) =>
        navigate(`/chat/${session.id}`, { state: { initialMessage: message, mentions, lenses } }),
    });
  }

  return (
    <Stack style={{ flex: 1, minHeight: 0 }} justify="center" p="md">
      <Container size="md" w="100%">
        <Box ta="center" mb="xl">
          <Title order={2}>How can I help?</Title>
          <Text c="dimmed" mt={4}>
            Ask about your portfolio or any Indian stock.
          </Text>
        </Box>
        <Composer key={prefill} onSubmit={start} busy={create.isPending} initialValue={prefill} autoFocus />
      </Container>
    </Stack>
  );
}
