import { parseSseFrame, readSse, splitSseBuffer } from "./sse";

describe("parseSseFrame", () => {
  it("reads the event name and JSON data", () => {
    expect(parseSseFrame('event: token\ndata: {"token":"Hi"}')).toEqual({
      event: "token",
      data: { token: "Hi" },
    });
  });
  it("joins multi-line data and defaults the event name", () => {
    expect(parseSseFrame('data: {"a":\ndata: 1}')).toEqual({ event: "message", data: { a: 1 } });
  });
  it("ignores comments and bad JSON", () => {
    expect(parseSseFrame(": keep-alive")).toBeNull();
    expect(parseSseFrame("event: x\ndata: {nope")).toBeNull();
  });
});

describe("splitSseBuffer", () => {
  it("keeps an unfinished frame for the next chunk", () => {
    const { frames, rest } = splitSseBuffer("event: a\ndata: 1\n\nevent: b\ndata: 2");
    expect(frames).toEqual(["event: a\ndata: 1"]);
    expect(rest).toBe("event: b\ndata: 2");
  });
  it("handles CRLF line endings", () => {
    expect(splitSseBuffer("data: 1\r\n\r\n").frames).toEqual(["data: 1"]);
  });
});

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(c) {
      chunks.forEach((ch) => c.enqueue(enc.encode(ch)));
      c.close();
    },
  });
}

describe("readSse", () => {
  it("delivers frames split across chunks, including a final frame without a blank line", async () => {
    const seen: unknown[] = [];
    await readSse(streamOf(['event: token\ndata: {"t":', '1}\n\nevent: final\ndata: {"t":2}']), (m) => {
      seen.push(m);
    });
    expect(seen).toEqual([
      { event: "token", data: { t: 1 } },
      { event: "final", data: { t: 2 } },
    ]);
  });
  it("stops when the handler returns true", async () => {
    const seen: string[] = [];
    await readSse(streamOf(["data: 1\n\ndata: 2\n\n"]), (m) => {
      seen.push(String(m.data));
      return true;
    });
    expect(seen).toEqual(["1"]);
  });
});
