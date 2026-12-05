import {
  Anchor,
  Box,
  Card,
  Container,
  Grid,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useChatSessions, useCreateSession } from "../../api/queries";
import { relativeTime } from "../../lib/format";
import { Composer } from "../chat/Composer";
import type { Mention } from "../chat/mentions";
import { Briefing } from "./Briefing";
import { HoldingsPanel } from "./HoldingsPanel";

export default function HomePage() {
  const navigate = useNavigate();
  const sessions = useChatSessions();
  const create = useCreateSession();
  const [prefill, setPrefill] = useState("");

  function start(message: string, mentions: Mention[]) {
    create.mutate(undefined, {
      onSuccess: (s) => navigate(`/chat/${s.id}`, { state: { initialMessage: message, mentions } }),
    });
  }

  const recent = (sessions.data?.sessions ?? []).slice(0, 4);

  return (
    <Stack gap={0} style={{ flex: 1, minHeight: 0 }}>
      <ScrollArea style={{ flex: 1 }}>
        <Container size="xl" py="lg">
          <Grid gap="xl">
            <Grid.Col span={{ base: 12, lg: 8 }}>
              <Stack gap="xl">
                <Briefing onAsk={setPrefill} />
                {recent.length > 0 && (
                  <div>
                    <Title order={4} mb="sm">
                      Recent conversations
                    </Title>
                    <SimpleGrid cols={{ base: 1, sm: 2 }}>
                      {recent.map((s) => (
                        <Card key={s.id} component={Link} to={`/chat/${s.id}`} padding="sm">
                          <Text fw={500} truncate>
                            {s.title || "New chat"}
                          </Text>
                          <Text size="xs" c="dimmed">
                            {relativeTime(s.updated_at)}
                          </Text>
                        </Card>
                      ))}
                    </SimpleGrid>
                    <Anchor component={Link} to="/chat" size="sm" mt="xs" display="inline-block">
                      All chats
                    </Anchor>
                  </div>
                )}
              </Stack>
            </Grid.Col>
            <Grid.Col span={{ base: 12, lg: 4 }}>
              <HoldingsPanel />
            </Grid.Col>
          </Grid>
        </Container>
      </ScrollArea>
      <Box style={{ borderTop: "1px solid var(--mantine-color-default-border)" }}>
        <Container size="md" py="sm">
          <Composer key={prefill} onSubmit={start} busy={create.isPending} initialValue={prefill} />
        </Container>
      </Box>
    </Stack>
  );
}
