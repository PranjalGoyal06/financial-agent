export interface SseMessage {
  event: string;
  data: unknown;
}

/** Parse one SSE frame ("event: x\ndata: {...}") into a message; null for comments or bad JSON. */
export function parseSseFrame(frame: string): SseMessage | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
  }
  if (dataLines.length === 0) return null;
  try {
    return { event, data: JSON.parse(dataLines.join("\n")) };
  } catch {
    return null;
  }
}

/**
 * Split a growing buffer into complete frames. Returns the frames and the
 * unfinished remainder to carry into the next chunk.
 */
export function splitSseBuffer(buffer: string): { frames: string[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const parts = normalized.split("\n\n");
  const rest = parts.pop() ?? "";
  return { frames: parts.filter((p) => p.trim().length > 0), rest };
}

/** Read an SSE response body to the end, calling onMessage for each frame. */
export async function readSse(
  body: ReadableStream<Uint8Array>,
  onMessage: (message: SseMessage) => boolean | void,
  signal?: AbortSignal,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (!signal?.aborted) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
      const { frames, rest } = splitSseBuffer(done ? buffer + "\n\n" : buffer);
      buffer = rest;
      for (const frame of frames) {
        const message = parseSseFrame(frame);
        // A handler returning true asks to stop reading.
        if (message && onMessage(message) === true) return;
      }
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}
