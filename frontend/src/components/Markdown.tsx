import DOMPurify from "dompurify";
import { marked } from "marked";

/** Render untrusted markdown (LLM output, artifacts) as sanitized HTML. */
export function renderMarkdown(content: string): string {
  const rawHtml = marked.parse(content ?? "", { async: false }) as string;
  return DOMPurify.sanitize(rawHtml);
}

export function Markdown({ content, className = "message-content" }: { content: string; className?: string }) {
  return <div className={className} dangerouslySetInnerHTML={{ __html: renderMarkdown(content) }} />;
}
