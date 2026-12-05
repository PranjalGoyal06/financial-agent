import { useCallback, useEffect, useRef, useState } from "react";

import { readSse, type SseMessage } from "./sse";

export type SseHandler = (message: SseMessage) => boolean | void;

/**
 * The app's one SSE hook. `start` opens a stream (GET or POST via fetch, so a
 * request body works too) and feeds every frame to the handler; starting again
 * or unmounting aborts the previous stream.
 */
export function useSse() {
  const controllerRef = useRef<AbortController | null>(null);
  const [streaming, setStreaming] = useState(false);

  const stop = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setStreaming(false);
  }, []);

  const start = useCallback(
    async (url: string, init: RequestInit, onMessage: SseHandler): Promise<"done" | "aborted"> => {
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      setStreaming(true);
      try {
        const response = await fetch(url, {
          ...init,
          headers: { Accept: "text/event-stream", ...init.headers },
          signal: controller.signal,
        });
        if (!response.ok || !response.body) {
          throw new Error(`Stream request failed (${response.status})`);
        }
        await readSse(response.body, onMessage, controller.signal);
        return controller.signal.aborted ? "aborted" : "done";
      } catch (err) {
        if (controller.signal.aborted) return "aborted";
        throw err;
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null;
          setStreaming(false);
        }
      }
    },
    [],
  );

  useEffect(() => () => controllerRef.current?.abort(), []);

  return { start, stop, streaming };
}
