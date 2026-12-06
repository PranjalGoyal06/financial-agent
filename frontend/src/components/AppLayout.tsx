import {
  ActionIcon,
  AppShell,
  Burger,
  Button,
  ScrollArea,
  Group,
  NavLink,
  Stack,
  Text,
  ThemeIcon,
  Tooltip,
  useComputedColorScheme,
  useMantineColorScheme,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { Archive, Briefcase, FlaskConical, Home, MessageSquare, Moon, Settings, Sun } from "lucide-react";
import { useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import { usePortfolio } from "../api/queries";
import { HoldingsPanel } from "../features/home/HoldingsPanel";

import { HealthIndicator } from "./HealthIndicator";
import { StockSearch } from "./StockSearch";

/** Pages where the holdings sidebar opens on arrival, and pages where it gets out of the way. */
const OPENS_HOLDINGS = new Set(["/home"]);
const CLOSES_HOLDINGS = new Set(["/portfolio", "/library"]);

const NAV = [
  { to: "/home", label: "Home", icon: Home },
  { to: "/portfolio", label: "Portfolio", icon: Briefcase },
  { to: "/chat", label: "Chat", icon: MessageSquare },
  { to: "/research", label: "Research", icon: FlaskConical },
  { to: "/library", label: "Library", icon: Archive },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const [opened, { toggle, close }] = useDisclosure();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { setColorScheme } = useMantineColorScheme();
  const scheme = useComputedColorScheme("dark");
  const [holdingsOpen, setHoldingsOpen] = useState(() => pathname === "/" || OPENS_HOLDINGS.has(pathname));
  const holdingsCount = usePortfolio().data?.total_holdings;

  function go(to: string) {
    close();
    if (OPENS_HOLDINGS.has(to)) setHoldingsOpen(true);
    if (CLOSES_HOLDINGS.has(to)) setHoldingsOpen(false);
  }

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 220, breakpoint: "sm", collapsed: { mobile: !opened } }}
      aside={{ width: 340, breakpoint: "md", collapsed: { desktop: !holdingsOpen, mobile: !holdingsOpen } }}
      padding={0}
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label="Toggle navigation"
            />
            <ThemeIcon variant="filled" size="md" radius="sm">
              <Text fw={800} size="sm">
                P
              </Text>
            </ThemeIcon>
            <Text fw={700} visibleFrom="xs">
              PAISA
            </Text>
          </Group>
          <StockSearch
            w={{ base: 180, sm: 340 }}
            placeholder="Search stocks to analyse"
            onSelect={(s) =>
              navigate("/chat", {
                state: {
                  prefill: `Analyse ${s.name} ($${s.symbol}): recent news, valuation and financial health.`,
                },
              })
            }
          />
          <Group gap="md" wrap="nowrap">
            <HealthIndicator />
            <Button
              variant={holdingsOpen ? "light" : "default"}
              size="xs"
              leftSection={<Briefcase size={14} />}
              onClick={() => setHoldingsOpen((o) => !o)}
              aria-pressed={holdingsOpen}
            >
              Holdings{holdingsCount !== undefined ? ` (${holdingsCount})` : ""}
            </Button>
            <Tooltip label={scheme === "dark" ? "Light mode" : "Dark mode"}>
              <ActionIcon
                variant="default"
                aria-label="Toggle colour scheme"
                onClick={() => setColorScheme(scheme === "dark" ? "light" : "dark")}
              >
                {scheme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
              </ActionIcon>
            </Tooltip>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <Stack gap={4}>
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              component={Link}
              to={to}
              label={label}
              leftSection={<Icon size={18} />}
              active={pathname === to || pathname.startsWith(`${to}/`)}
              onClick={() => go(to)}
              style={{ borderRadius: "var(--mantine-radius-md)" }}
            />
          ))}
        </Stack>
        <Text size="xs" c="dimmed" mt="auto" px="sm">
          Portfolio Analysis & Investment Strategist Agent
        </Text>
      </AppShell.Navbar>

      <AppShell.Aside p="md">
        <AppShell.Section grow component={ScrollArea}>
          <HoldingsPanel onClose={() => setHoldingsOpen(false)} />
        </AppShell.Section>
      </AppShell.Aside>

      <AppShell.Main h="100dvh" style={{ display: "flex", flexDirection: "column" }}>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
