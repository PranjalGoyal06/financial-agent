import { Alert, Button, Center, Loader } from "@mantine/core";
import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";

interface Props {
  isLoading: boolean;
  error: Error | null;
  onRetry?: () => void;
  children: ReactNode;
}

/** Loading spinner, error with retry, or the content. */
export function QueryState({ isLoading, error, onRetry, children }: Props) {
  if (isLoading) {
    return (
      <Center h={160}>
        <Loader size="sm" />
      </Center>
    );
  }
  if (error) {
    return (
      <Alert color="red" icon={<AlertCircle size={16} />} title="Could not load this">
        {error.message}
        {onRetry && (
          <Button size="xs" variant="light" color="red" ml="sm" onClick={onRetry}>
            Retry
          </Button>
        )}
      </Alert>
    );
  }
  return <>{children}</>;
}
