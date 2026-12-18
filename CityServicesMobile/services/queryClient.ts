import { QueryClient } from '@tanstack/react-query';

import { ApiError } from './apiError';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Retry transient failures (network errors and unexpected throws) up to twice; other
      // ApiErrors (access, state, server) will not fix themselves.
      retry: (failureCount, error) =>
        (!(error instanceof ApiError) || error.code === 'network') && failureCount < 2,
    },
  },
});
