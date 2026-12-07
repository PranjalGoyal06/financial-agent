/**
 * Short names for generated API schemas, plus the one shape the schema cannot
 * describe: events pushed over the research SSE stream.
 */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type ModelCatalog = Schemas["ModelCatalog"];
export type ChatSession = Schemas["ChatSessionResponse"];
export type ChatMessage = Schemas["ChatMessageResponse"];
export type Health = Schemas["ChatHealthResponse"];
export type Briefing = Schemas["BriefingResponse"];

export type UploadResult = Schemas["UploadResult"];
export type UploadError = Schemas["UploadFieldError"];
export type Watchlist = Schemas["Watchlist"];
export type StockMatch = Schemas["StockResponse"];
export type Artifact = Schemas["ArtifactResponse"];
export type RunStatus = Schemas["RunStatusResponse"]["status"];

/**
 * A research run event. Rows from /research/events match Schemas["RunEvent"];
 * events from the SSE stream also carry run_id, and the closing run_* events
 * carry only event_type, run_id and timestamp.
 */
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
