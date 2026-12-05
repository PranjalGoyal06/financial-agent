import { Box, Group } from "@mantine/core";
import { Outlet } from "react-router-dom";

import { SessionList } from "./SessionList";

export default function ChatLayout() {
  return (
    <Group align="stretch" gap={0} wrap="nowrap" style={{ flex: 1, minHeight: 0 }}>
      <Box
        w={260}
        visibleFrom="md"
        style={{
          borderRight: "1px solid var(--mantine-color-default-border)",
          display: "flex",
          flexDirection: "column",
        }}
      >
        <SessionList />
      </Box>
      <Box style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
        <Outlet />
      </Box>
    </Group>
  );
}
