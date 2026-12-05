import { Alert, Button, FileButton, Group, List, Text } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { Upload } from "lucide-react";
import { useState } from "react";

import { useUploadTradebook } from "../../api/queries";
import type { UploadError } from "../../api/types";

export function UploadTradebook() {
  const upload = useUploadTradebook();
  const [rows, setRows] = useState<UploadError[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);

  function onFile(file: File | null) {
    if (!file) return;
    setRows([]);
    setWarnings([]);
    upload.mutate(file, {
      onSuccess: (res) => {
        setWarnings(res.warnings ?? []);
        notifications.show({
          color: "teal",
          title: "Tradebook imported",
          message: `${res.imported_count} holdings imported.`,
        });
      },
      onError: (err) => setRows((err as Error & { rows?: UploadError[] }).rows ?? []),
    });
  }

  return (
    <>
      <Group gap="xs">
        <FileButton onChange={onFile} accept=".csv,text/csv">
          {(props) => (
            <Button {...props} leftSection={<Upload size={16} />} variant="light" loading={upload.isPending}>
              Upload tradebook CSV
            </Button>
          )}
        </FileButton>
      </Group>
      {rows.length > 0 && (
        <Alert color="red" title="Some rows were rejected" mt="sm">
          <List size="sm">
            {rows.map((r) => (
              <List.Item key={`${r.row}-${r.field}`}>
                Row {r.row}, {r.field}: {r.message}
              </List.Item>
            ))}
          </List>
        </Alert>
      )}
      {warnings.length > 0 && (
        <Alert color="yellow" title="Imported with warnings" mt="sm">
          {warnings.map((w) => (
            <Text size="sm" key={w}>
              {w}
            </Text>
          ))}
        </Alert>
      )}
    </>
  );
}
