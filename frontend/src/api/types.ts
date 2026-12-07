/**
 * Response shapes for endpoints that return plain dicts (no response_model in
 * the backend yet). Everything with a response model comes from ./schema.
 */
import type { components } from "./schema";

export type ModelCatalog = components["schemas"]["ModelCatalog"];
export type ChatSession = components["schemas"]["ChatSessionResponse"];
export type ChatMessage = components["schemas"]["ChatMessageResponse"];
export type Health = components["schemas"]["ChatHealthResponse"];
export type Briefing = components["schemas"]["BriefingResponse"];
export type TrackRecordSummary = components["schemas"]["TrackRecordSummary"];
export type TickerTrackRecord = components["schemas"]["TickerTrackRecord"];
export type VerdictHorizonStats = components["schemas"]["VerdictHorizonStats"];

export type Recommendation = "buy" | "add" | "hold" | "reduce" | "watch" | "no_action" | "insufficient_data";

export interface Holding {
  id: string;
  raw_ticker: string;
  canonical_ticker: string;
  exchange: string;
  asset_class: string;
  quantity: number;
  avg_cost: number;
  currency: string;
  purchase_date: string | null;
  created_at: string;
}

export interface PortfolioResponse {
  user_id: string;
  portfolio_id: string;
  holdings: Holding[];
  total_holdings: number;
  realized_pnl?: number;
  updated_at: string | null;
}

export interface ValuedHolding extends Holding {
  market_value: number | null;
  unrealized_pnl_pct: number | null;
  recommendation: Recommendation | null;
  confidence_score: number | null;
  last_updated: string | null;
  run_id: string | null;
}

export interface ValuedPortfolio {
  summary: { total_market_value: number; total_unrealized_pnl: number; realized_pnl: number };
  holdings: ValuedHolding[];
}

export interface Quote {
  ticker: string;
  price: number;
  day_change: number | null;
  day_change_pct: number | null;
  sparkline?: number[];
  error?: string;
}

export type QuoteMap = Record<string, Quote>;

export interface UploadError {
  row: number;
  field: string;
  message: string;
}

export interface UploadResult {
  imported_count: number;
  warnings?: string[];
}

export interface Watchlist {
  id: string;
  name: string;
  slug: string;
  type: string;
}

export interface StockMatch {
  symbol: string;
  name: string;
  exchange: string;
}

export interface Artifact {
  id: string;
  title: string;
  source_type: string;
  source_ref_id: string | null;
  content_markdown: string;
  tags: string[];
  metadata_json: Record<string, unknown> | null;
  created_at: string | null;
}

export type RunStatus = "running" | "completed" | "failed" | "cancelled";

export interface ResearchRun {
  id: string;
  title: string | null;
  status: RunStatus;
  started_at: string;
  completed_at: string | null;
}

export interface RunStatusResponse {
  run_id: string;
  status: RunStatus;
  failed_sections: number;
  errors: string[];
}

export interface ResearchEvent {
  timestamp: string;
  run_id?: string;
  node?: string;
  target?: string | null;
  event_type: string;
  level?: string;
  summary?: string;
  payload?: Record<string, unknown>;
}

export interface ResearchSchedule {
  id: string;
  cron_expression: string;
  watchlist_id: string | null;
  watchlist_name: string | null;
  is_active: boolean;
  next_run_time: string | null;
  created_at: string | null;
}
