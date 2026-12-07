import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { keys, useModels } from "../../api/queries";
import {
  applyChatEvent,
  type ChatStreamEvent,
  type ContentBlock,
  interruptRunning,
  type UiMessage,
} from "../../lib/chatBlocks";
import { useModelChoice, validChoice } from "../../lib/modelChoice";
import { useSse } from "../../lib/useSse";
import type { ChatSession } from "../../api/types";
import type { Lens } from "./commands";
import type { Mention } from "./mentions";

let localId = 0;
const nextId = () => `local-${++localId}`;

/**
 * Send a chat turn and stream the reply. While a turn is in flight its
 * messages live in `pending`; once the server has stored the turn the session
 * is refetched and the stored history takes over.
 */
export function useChatStream(sessionId: string | undefined) {
  const qc = useQueryClient();
  const { start, stop, streaming } = useSse();
  const [pending, setPending] = useState<UiMessage[]>([]);
  const [draft, setDraft] = useState<ContentBlock[]>([]);
  const { data: catalog } = useModels();
  const [choice] = useModelChoice();

  const send = useCallback(
    async (message: string, mentions: Mention[] = [], lenses: Lens[] = []) => {
      if (!sessionId) return;
      setPending((p) => [...p, { id: nextId(), role: "user", text: message }]);
      setDraft([]);
      const model = validChoice(choice, catalog);
      let blocks: ContentBlock[] = [];
      let failure: string | null = null;

      let outcome: "done" | "aborted" = "done";
      try {
        outcome = await start(
          "/api/v1/chat",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              message,
              thread_id: sessionId,
              mentions,
              lenses,
              llm_provider: model?.provider ?? null,
              llm_model: model?.model ?? null,
            }),
          },
          (msg) => {
            if (msg.event === "error") {
              failure = (msg.data as { message?: string })?.message ?? "The reply failed.";
              return true;
            }
            if (msg.event === "session_title") {
              // The first reply titled the session: show it in the sidebar right away.
              const { title } = msg.data as { title: string };
              qc.setQueryData<ChatSession>(keys.session(sessionId), (old) => (old ? { ...old, title } : old));
              void qc.invalidateQueries({ queryKey: keys.sessions });
              return;
            }
            blocks = applyChatEvent(blocks, msg as ChatStreamEvent);
            setDraft(blocks);
          },
        );
      } catch (err) {
        failure = err instanceof Error ? err.message : "The reply failed.";
      }

      const finished: UiMessage[] = [];
      if (blocks.length) finished.push({ id: nextId(), role: "assistant", blocks: interruptRunning(blocks) });
      if (failure) finished.push({ id: nextId(), role: "error", text: failure });
      setDraft([]);
      setPending((p) => [...p, ...finished]);

      void qc.invalidateQueries({ queryKey: keys.sessions });
      if (outcome === "done" && !failure) {
        // The server has stored the turn: show the stored version.
        await qc.refetchQueries({ queryKey: keys.session(sessionId) });
        setPending([]);
      }
    },
    [sessionId, start, qc, choice, catalog],
  );

  const reset = useCallback(() => {
    stop();
    setPending([]);
    setDraft([]);
  }, [stop]);

  return { send, stop, reset, streaming, pending, draft };
}
