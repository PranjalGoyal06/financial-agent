import { ActionIcon, Code, Modal, Table, Text } from "@mantine/core";
import { Trash2 } from "lucide-react";

import { useResearchMutations, useSchedules } from "../../api/queries";
import { QueryState } from "../../components/QueryState";
import { formatDateTime } from "../../lib/format";

export function SchedulesModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const schedules = useSchedules();
  const { unschedule } = useResearchMutations();
  return (
    <Modal opened={opened} onClose={onClose} title="Scheduled research" size="lg" centered>
      <QueryState isLoading={schedules.isLoading} error={schedules.error}>
        {schedules.data?.length === 0 ? (
          <Text c="dimmed" size="sm">
            Nothing scheduled.
          </Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Schedule</Table.Th>
                <Table.Th>Watchlist</Table.Th>
                <Table.Th>Next run</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {schedules.data?.map((s) => (
                <Table.Tr key={s.id}>
                  <Table.Td>
                    <Code>{s.cron_expression}</Code>
                  </Table.Td>
                  <Table.Td>{s.watchlist_name ?? "Portfolio"}</Table.Td>
                  <Table.Td>{formatDateTime(s.next_run_time)}</Table.Td>
                  <Table.Td>
                    <ActionIcon
                      variant="subtle"
                      color="red"
                      aria-label="Delete schedule"
                      loading={unschedule.isPending && unschedule.variables === s.id}
                      onClick={() => unschedule.mutate(s.id)}
                    >
                      <Trash2 size={16} />
                    </ActionIcon>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </QueryState>
    </Modal>
  );
}
