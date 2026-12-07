import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, call, callAs } from "./client";
import type {
  Artifact,
  PortfolioResponse,
  QuoteMap,
  ResearchRun,
  ResearchSchedule,
  RunStatusResponse,
  StockMatch,
  ValuedPortfolio,
  Watchlist,
} from "./types";

export const keys = {
  health: ["health"] as const,
  models: ["models"] as const,
  sessions: ["chat", "sessions"] as const,
  session: (id: string) => ["chat", "sessions", id] as const,
  portfolio: ["portfolio"] as const,
  valued: ["portfolio", "valued"] as const,
  quotes: ["portfolio", "quotes"] as const,
  watchlists: ["watchlists"] as const,
  watchlistItems: (id: string) => ["watchlists", id, "items"] as const,
  briefing: ["briefing"] as const,
  artifacts: ["artifacts"] as const,
  runs: ["research", "runs"] as const,
  runStatus: (id: string) => ["research", "status", id] as const,
  schedules: ["research", "schedules"] as const,
  trackRecord: ["research", "track-record"] as const,
  tickerTrackRecord: (ticker: string) => ["research", "track-record", ticker] as const,
  stockSearch: (q: string) => ["search", q] as const,
};

// ── Reads ────────────────────────────────────────────────────────────────────

export const useHealth = () =>
  useQuery({
    queryKey: keys.health,
    queryFn: () => call(api.GET("/api/v1/health")),
    refetchInterval: 60_000,
    retry: false,
  });

export const useModels = () =>
  useQuery({ queryKey: keys.models, queryFn: () => call(api.GET("/api/v1/models")), staleTime: 5 * 60_000 });

export const useChatSessions = () =>
  useQuery({ queryKey: keys.sessions, queryFn: () => call(api.GET("/api/v1/chat/sessions")) });

export const useChatSession = (id: string | undefined) =>
  useQuery({
    queryKey: keys.session(id ?? ""),
    queryFn: () =>
      call(api.GET("/api/v1/chat/sessions/{session_id}", { params: { path: { session_id: id! } } })),
    enabled: !!id,
  });

export const usePortfolio = () =>
  useQuery({
    queryKey: keys.portfolio,
    queryFn: () => callAs<PortfolioResponse>(api.GET("/api/v1/portfolio")),
  });

export const useValuedPortfolio = () =>
  useQuery({
    queryKey: keys.valued,
    queryFn: () => callAs<ValuedPortfolio>(api.GET("/api/v1/portfolio/valued")),
  });

export const useQuotes = (enabled = true) =>
  useQuery({
    queryKey: keys.quotes,
    queryFn: () => callAs<QuoteMap>(api.GET("/api/v1/portfolio/quotes")),
    enabled,
    staleTime: 60_000,
  });

export const useWatchlists = () =>
  useQuery({
    queryKey: keys.watchlists,
    queryFn: async () =>
      (await callAs<{ watchlists: Watchlist[] }>(api.GET("/api/v1/watchlists"))).watchlists,
  });

export const useWatchlistItems = (id: string | null) =>
  useQuery({
    queryKey: keys.watchlistItems(id ?? ""),
    queryFn: async () =>
      (
        await callAs<{ tickers: string[] }>(
          api.GET("/api/v1/watchlists/{watchlist_id}/items", { params: { path: { watchlist_id: id! } } }),
        )
      ).tickers,
    enabled: !!id,
  });

export const useBriefing = () =>
  useQuery({
    queryKey: keys.briefing,
    queryFn: () => call(api.GET("/api/v1/briefing/")),
    staleTime: 5 * 60_000,
  });

export const useArtifacts = () =>
  useQuery({
    queryKey: keys.artifacts,
    queryFn: async () => (await callAs<{ artifacts: Artifact[] }>(api.GET("/api/v1/artifacts"))).artifacts,
  });

export const useResearchRuns = () =>
  useQuery({
    queryKey: keys.runs,
    queryFn: async () => (await callAs<{ runs: ResearchRun[] }>(api.GET("/api/v1/research/runs"))).runs,
    // Keep the list fresh while anything is running.
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 15_000 : false),
  });

export const useRunStatus = (id: string | undefined) =>
  useQuery({
    queryKey: keys.runStatus(id ?? ""),
    queryFn: () =>
      callAs<RunStatusResponse>(
        api.GET("/api/v1/research/status/{run_id}", { params: { path: { run_id: id! } } }),
      ),
    enabled: !!id,
  });

export const useSchedules = () =>
  useQuery({
    queryKey: keys.schedules,
    queryFn: async () =>
      (await callAs<{ schedules: ResearchSchedule[] }>(api.GET("/api/v1/research/schedules"))).schedules,
  });

export const useTrackRecord = () =>
  useQuery({
    queryKey: keys.trackRecord,
    queryFn: () => call(api.GET("/api/v1/research/track-record")),
    staleTime: 10 * 60_000,
  });

export const useTickerTrackRecord = (ticker: string | null) =>
  useQuery({
    queryKey: keys.tickerTrackRecord(ticker ?? ""),
    queryFn: () =>
      call(api.GET("/api/v1/research/track-record/{ticker}", { params: { path: { ticker: ticker! } } })),
    enabled: !!ticker,
    staleTime: 10 * 60_000,
  });

export const useStockSearch = (q: string) =>
  useQuery({
    queryKey: keys.stockSearch(q),
    queryFn: () => callAs<StockMatch[]>(api.GET("/api/v1/search/stocks", { params: { query: { q } } })),
    enabled: q.trim().length > 0,
    staleTime: 5 * 60_000,
  });

// ── Writes ───────────────────────────────────────────────────────────────────

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => call(api.POST("/api/v1/chat/sessions")),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.sessions }),
  });
}

export function useRenameSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      call(
        api.PATCH("/api/v1/chat/sessions/{session_id}", {
          params: { path: { session_id: id } },
          body: { title },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.sessions }),
  });
}

export function useDeleteSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(api.DELETE("/api/v1/chat/sessions/{session_id}", { params: { path: { session_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.sessions }),
  });
}

export function useUploadTradebook() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      const response = await fetch("/api/v1/portfolio/upload", { method: "POST", body });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload?.detail ?? payload;
        const err = new Error(detail?.message ?? `Upload failed (${response.status})`) as Error & {
          rows?: { row: number; field: string; message: string }[];
        };
        err.rows = detail?.errors ?? [];
        throw err;
      }
      return payload as { imported_count: number; warnings?: string[] };
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.portfolio }),
  });
}

export function useWatchlistMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: keys.watchlists });
  return {
    create: useMutation({
      mutationFn: (name: string) => callAs<Watchlist>(api.POST("/api/v1/watchlists", { body: { name } })),
      onSuccess: refresh,
    }),
    rename: useMutation({
      mutationFn: ({ id, name }: { id: string; name: string }) =>
        call(
          api.PATCH("/api/v1/watchlists/{watchlist_id}", {
            params: { path: { watchlist_id: id } },
            body: { name },
          }),
        ),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) =>
        call(api.DELETE("/api/v1/watchlists/{watchlist_id}", { params: { path: { watchlist_id: id } } })),
      onSuccess: refresh,
    }),
    addItem: useMutation({
      mutationFn: ({ id, ticker }: { id: string; ticker: string }) =>
        call(
          api.POST("/api/v1/watchlists/{watchlist_id}/items", {
            params: { path: { watchlist_id: id } },
            body: { ticker },
          }),
        ),
      onSuccess: refresh,
    }),
    removeItem: useMutation({
      mutationFn: ({ id, ticker }: { id: string; ticker: string }) =>
        call(
          api.DELETE("/api/v1/watchlists/{watchlist_id}/items/{ticker}", {
            params: { path: { watchlist_id: id, ticker } },
          }),
        ),
      onSuccess: refresh,
    }),
  };
}

export function useArtifactMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: keys.artifacts });
  return {
    create: useMutation({
      mutationFn: (body: { title: string; content_markdown: string; type: string }) =>
        call(
          api.POST("/api/v1/artifacts", {
            body: {
              title: body.title,
              content_markdown: body.content_markdown,
              tags: [`type:${body.type}`],
              source_type: "user_upload",
              metadata_json: { artifact_type: body.type },
            },
          }),
        ),
      onSuccess: refresh,
    }),
    rename: useMutation({
      mutationFn: ({ id, title }: { id: string; title: string }) =>
        call(
          api.PATCH("/api/v1/artifacts/{artifact_id}", {
            params: { path: { artifact_id: id } },
            body: { title },
          }),
        ),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) =>
        call(api.DELETE("/api/v1/artifacts/{artifact_id}", { params: { path: { artifact_id: id } } })),
      onSuccess: refresh,
    }),
  };
}

export function useResearchMutations() {
  const qc = useQueryClient();
  const refreshRuns = () => qc.invalidateQueries({ queryKey: ["research"] });
  return {
    trigger: useMutation({
      mutationFn: (watchlistId: string | null) =>
        callAs<{ run_id: string }>(
          api.POST("/api/v1/research/trigger", {
            params: { query: { watchlist_id: watchlistId ?? undefined } },
          }),
        ),
      onSuccess: refreshRuns,
    }),
    resume: useMutation({
      mutationFn: (runId: string) =>
        call(api.POST("/api/v1/research/resume/{run_id}", { params: { path: { run_id: runId } } })),
      onSuccess: refreshRuns,
    }),
    cancel: useMutation({
      mutationFn: (runId: string) =>
        call(api.POST("/api/v1/research/cancel/{run_id}", { params: { path: { run_id: runId } } })),
      onSuccess: refreshRuns,
    }),
    rename: useMutation({
      mutationFn: ({ id, title }: { id: string; title: string }) =>
        call(
          api.PATCH("/api/v1/research/runs/{run_id}", { params: { path: { run_id: id } }, body: { title } }),
        ),
      onSuccess: refreshRuns,
    }),
    remove: useMutation({
      mutationFn: (id: string) =>
        call(api.DELETE("/api/v1/research/runs/{run_id}", { params: { path: { run_id: id } } })),
      onSuccess: refreshRuns,
    }),
    schedule: useMutation({
      mutationFn: ({ cron, watchlistId }: { cron: string; watchlistId: string | null }) =>
        call(
          api.POST("/api/v1/research/schedule", {
            params: { query: { cron_expression: cron, watchlist_id: watchlistId ?? undefined } },
          }),
        ),
      onSuccess: refreshRuns,
    }),
    unschedule: useMutation({
      mutationFn: (id: string) =>
        call(
          api.DELETE("/api/v1/research/schedules/{schedule_id}", { params: { path: { schedule_id: id } } }),
        ),
      onSuccess: refreshRuns,
    }),
  };
}

/** Markdown report and evidence for one research product. */
export async function fetchResearchArtifact(
  runId: string,
  type: "macro" | "sector" | "ticker" | "portfolio",
  target?: string,
) {
  return callAs<{ content_markdown?: string; evidence_pack?: unknown[]; title?: string }>(
    api.GET("/api/v1/research/artifact/{run_id}/{artifact_type}", {
      params: { path: { run_id: runId, artifact_type: type }, query: { target: target ?? null } },
    }),
  );
}
