import { QueryClient } from '@tanstack/react-query';

import { ApiError } from './apiError';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Access and state errors will not fix themselves; only retry transient failures.
      retry: (failureCount, error) => !(error instanceof ApiError) && failureCount < 2,
    },
  },
});
