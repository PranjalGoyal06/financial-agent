import type { ModelCatalog } from "../api/types";
import { decodeChoice, encodeChoice, modelOptions, validChoice } from "./modelChoice";

const catalog: ModelCatalog = {
  default_provider: "gemini",
  providers: [
    { id: "groq", label: "Groq", configured: true, local: false, models: ["openai/gpt-oss-120b"] },
    { id: "gemini", label: "Google Gemini", configured: false, local: false, models: ["gemini-3.6-flash"] },
    { id: "ollama", label: "Ollama (local)", configured: true, local: true, models: ["gemma4:e4b"] },
  ],
  routes: { chat: ["gemini"] },
};

describe("model choice", () => {
  it("round-trips model ids that contain colons and slashes", () => {
    const c = { provider: "ollama", model: "gemma4:e4b" };
    expect(decodeChoice(encodeChoice(c))).toEqual(c);
    expect(decodeChoice(encodeChoice({ provider: "groq", model: "openai/gpt-oss-120b" }))?.model).toBe(
      "openai/gpt-oss-120b",
    );
  });
  it("lists only configured providers and labels local models", () => {
    const opts = modelOptions(catalog);
    expect(opts.map((o) => o.group)).toEqual(["Groq", "Ollama (local)"]);
    expect(opts[1].items[0].label).toBe("gemma4:e4b (local)");
  });
  it("drops a stored choice the server no longer offers", () => {
    expect(validChoice({ provider: "groq", model: "openai/gpt-oss-120b" }, catalog)).not.toBeNull();
    expect(validChoice({ provider: "gemini", model: "gemini-3.6-flash" }, catalog)).toBeNull();
    expect(validChoice({ provider: "groq", model: "old-model" }, catalog)).toBeNull();
  });
});
