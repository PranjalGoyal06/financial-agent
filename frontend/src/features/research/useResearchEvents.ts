import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { ResearchEvent } from "../../api/types";
import { deriveRunView } from "../../lib/research";
import { useSse } from "../../lib/useSse";

const TERMINAL = new Set(["run_completed", "run_failed", "run_cancelled"]);

/**
 * Replay a run's event log and follow it live until the server ends the stream. Mount it
 * keyed by run id: the state starts empty for each run.
 */
export function useResearchEvents(runId: string | undefined) {
  const qc = useQueryClient();
  const { start, stop } = useSse();
  const [events, setEvents] = useState<ResearchEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!runId) return;
    const seen = new Set<string>();
    start(`/api/v1/research/stream/${encodeURIComponent(runId)}`, { method: "GET" }, (msg) => {
      const ev = msg.data as ResearchEvent;
      const key = `${ev.timestamp}|${ev.node}|${ev.event_type}|${ev.target ?? ""}|${ev.summary ?? ""}`;
      if (seen.has(key)) return;
      seen.add(key);
      setEvents((prev) => [...prev, ev]);
      // A resumed run has more than one terminal event in its log, so read on:
      // the server closes the stream once the run has really ended.
      if (TERMINAL.has(ev.event_type)) void qc.invalidateQueries({ queryKey: ["research"] });
    }).catch((err: Error) => setError(err.message));
    return stop;
  }, [runId, attempt, start, stop, qc]);

  const view = useMemo(() => deriveRunView(events), [events]);
  // Resuming a run reopens the stream from the start of its log.
  const restart = useCallback(() => {
    setEvents([]);
    setError(null);
    setAttempt((n) => n + 1);
  }, []);
  return { events, view, error, restart };
}
