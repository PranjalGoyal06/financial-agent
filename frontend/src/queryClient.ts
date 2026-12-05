import { notifications } from "@mantine/notifications";
import { MutationCache, QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
  // Every failed write gets a visible notice; reads show their own error states.
  mutationCache: new MutationCache({
    onError: (error) =>
      notifications.show({ color: "red", title: "Something went wrong", message: error.message }),
  }),
});
