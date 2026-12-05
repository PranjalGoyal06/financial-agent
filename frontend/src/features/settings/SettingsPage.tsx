import {
  Button,
  Card,
  Code,
  Container,
  Group,
  type MantineColorScheme,
  ScrollArea,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  Title,
  useMantineColorScheme,
} from "@mantine/core";
import { modals } from "@mantine/modals";

import { useModels } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { decodeChoice, encodeChoice, modelOptions, useModelChoice, validChoice } from "../../lib/modelChoice";

const ROLE_LABELS: Record<string, string> = {
  chat: "Chat",
  commands: "Slash commands",
  research_light: "Research: queries and triage",
  research_analysis: "Research: analysis",
  research_cio: "Research: CIO review",
};

export default function SettingsPage() {
  const { colorScheme, setColorScheme } = useMantineColorScheme();
  const models = useModels();
  const [choice, setChoice] = useModelChoice();
  const current = validChoice(choice, models.data);

  return (
    <ScrollArea style={{ flex: 1 }}>
      <Container size="md" py="lg">
        <Title order={2} mb="lg">
          Settings
        </Title>
        <Stack gap="lg">
          <Card>
            <Title order={4} mb="sm">
              Appearance
            </Title>
            <Group justify="space-between">
              <Text size="sm">Colour scheme</Text>
              <SegmentedControl
                value={colorScheme}
                onChange={(v) => setColorScheme(v as MantineColorScheme)}
                data={[
                  { label: "Light", value: "light" },
                  { label: "Dark", value: "dark" },
                  { label: "System", value: "auto" },
                ]}
              />
            </Group>
          </Card>

          <Card>
            <Title order={4} mb="sm">
              Models
            </Title>
            <QueryState isLoading={models.isLoading} error={models.error} onRetry={() => models.refetch()}>
              <Stack>
                <Group justify="space-between" align="flex-end" wrap="wrap">
                  <div>
                    <Text size="sm">Chat model</Text>
                    <Text size="xs" c="dimmed">
                      Leave empty to use the server's chat route. Only configured providers are listed.
                    </Text>
                  </div>
                  <Select
                    w={280}
                    aria-label="Chat model"
                    placeholder="Server default"
                    data={modelOptions(models.data)}
                    value={current ? encodeChoice(current) : null}
                    onChange={(v) => setChoice(decodeChoice(v))}
                    clearable
                  />
                </Group>
                <div>
                  <Text size="sm" mb={4}>
                    Server routing
                  </Text>
                  <Text size="xs" c="dimmed" mb="xs">
                    Set with the <Code>LLM_ROUTE_*</Code> variables in <Code>.env</Code>; the first provider
                    is tried first.
                  </Text>
                  <Table>
                    <Table.Tbody>
                      {Object.entries(models.data?.routes ?? {}).map(([role, chain]) => (
                        <Table.Tr key={role}>
                          <Table.Td>{ROLE_LABELS[role] ?? role}</Table.Td>
                          <Table.Td>
                            <Code>{chain.join(" → ")}</Code>
                          </Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                </div>
              </Stack>
            </QueryState>
          </Card>

          <Card>
            <Title order={4} mb="sm">
              Local data
            </Title>
            <Group justify="space-between">
              <Text size="sm">
                Forget this browser's preferences (model and colour scheme). Server data is not touched.
              </Text>
              <Button
                color="red"
                variant="light"
                onClick={() =>
                  modals.openConfirmModal({
                    title: "Reset local preferences?",
                    labels: { confirm: "Reset", cancel: "Cancel" },
                    confirmProps: { color: "red" },
                    onConfirm: () => {
                      localStorage.clear();
                      window.location.reload();
                    },
                  })
                }
              >
                Reset
              </Button>
            </Group>
          </Card>
        </Stack>
      </Container>
    </ScrollArea>
  );
}
