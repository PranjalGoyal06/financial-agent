import { Container, ScrollArea, Tabs, Title } from "@mantine/core";
import { useSearchParams } from "react-router-dom";

import { HoldingsTab } from "./HoldingsTab";
import { WatchlistsTab } from "./WatchlistsTab";

export default function PortfolioPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "watchlists" ? "watchlists" : "holdings";

  return (
    <ScrollArea style={{ flex: 1 }}>
      <Container size="xl" py="lg">
        <Title order={2} mb="md">
          Portfolio
        </Title>
        <Tabs
          value={tab}
          onChange={(v) => setParams(v === "watchlists" ? { tab: v } : {})}
          keepMounted={false}
        >
          <Tabs.List mb="lg">
            <Tabs.Tab value="holdings">Holdings</Tabs.Tab>
            <Tabs.Tab value="watchlists">Watchlists</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="holdings">
            <HoldingsTab />
          </Tabs.Panel>
          <Tabs.Panel value="watchlists">
            <WatchlistsTab />
          </Tabs.Panel>
        </Tabs>
      </Container>
    </ScrollArea>
  );
}
