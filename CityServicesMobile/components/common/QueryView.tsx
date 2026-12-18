import type { UseQueryResult } from '@tanstack/react-query';
import { CloudOff, SearchX } from 'lucide-react-native';
import type { ReactNode } from 'react';

import { ApiError } from '@/services/apiError';

import { EmptyState } from './EmptyState';
import { LoadingIndicator } from './LoadingIndicator';

export interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  loadingMessage?: string;
  children: (data: T) => ReactNode;
}

/** Renders a query's loading and error states consistently, then its data. */
export function QueryView<T>({ query, loadingMessage, children }: QueryViewProps<T>) {
  if (query.isPending) {
    return <LoadingIndicator message={loadingMessage ?? 'Loading…'} fullScreen />;
  }
  // isLoadingError is isError with no data: a failed background refetch keeps cached data on screen.
  if (query.isLoadingError) {
    const error = query.error;
    if (
      error instanceof ApiError &&
      ['not_found', 'forbidden', 'not_configured', 'unauthorized'].includes(error.code)
    ) {
      return <EmptyState icon={SearchX} title="Not available" message={error.message} />;
    }
    return (
      <EmptyState
        icon={CloudOff}
        tone="error"
        title="Could not load this information"
        message="Check your connection and try again."
        actionLabel="Try Again"
        onAction={() => void query.refetch()}
      />
    );
  }
  return <>{children(query.data)}</>;
}
