import { Box, type BoxProps } from "@mantine/core";
import { useMemo } from "react";

import { renderMarkdown } from "../lib/markdown";

export function Markdown({ content, ...props }: { content: string } & BoxProps) {
  const html = useMemo(() => renderMarkdown(content), [content]);
  return <Box className="markdown" {...props} dangerouslySetInnerHTML={{ __html: html }} />;
}
