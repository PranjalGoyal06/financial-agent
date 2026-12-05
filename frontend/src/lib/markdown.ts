import DOMPurify from "dompurify";
import { marked } from "marked";

/** Render untrusted markdown (model output, artifacts) as sanitized HTML. */
export function renderMarkdown(content: string): string {
  return DOMPurify.sanitize(marked.parse(content ?? "", { async: false }) as string);
}
