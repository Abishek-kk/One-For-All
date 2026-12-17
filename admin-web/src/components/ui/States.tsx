import { AlertTriangle, Inbox, PlugZap, RotateCw } from 'lucide-react';
import type { ReactNode } from 'react';

import { ApiError, errorMessage } from '@/api/apiError';

import { Button } from './Button';

export function Spinner({ className = 'size-4' }: { className?: string }) {
  return <span aria-hidden className={`inline-block animate-spin rounded-full border-2 border-current border-r-transparent ${className}`} />;
}

/** Placeholder rows while a list loads. */
export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="divide-y divide-slate-100">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="flex items-center gap-3 px-4 py-3">
          <div className="h-3 w-20 animate-pulse rounded bg-slate-100" />
          <div className="h-3 flex-1 animate-pulse rounded bg-slate-100" />
          <div className="h-3 w-16 animate-pulse rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, children, icon = <Inbox className="size-5" /> }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-10 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-slate-100 text-slate-500">{icon}</span>
      <p className="text-sm font-medium text-slate-800">{title}</p>
      {children ? <div className="max-w-sm text-xs leading-5 text-slate-500">{children}</div> : null}
    </div>
  );
}

/** A failed section, with the server's message and a retry. */
export function ErrorState({ error, onRetry, compact = false }: { error: unknown; onRetry?: () => void; compact?: boolean }) {
  const offline = error instanceof ApiError && error.code === 'network';
  const Icon = offline ? PlugZap : AlertTriangle;
  return (
    <div role="alert" className={`flex flex-col items-center justify-center gap-2 text-center ${compact ? 'px-3 py-4' : 'px-6 py-10'}`}>
      <span className="flex size-10 items-center justify-center rounded-full bg-red-50 text-red-700">
        <Icon className="size-5" aria-hidden />
      </span>
      <p className="text-sm font-medium text-slate-800">{offline ? 'Server unreachable' : 'Could not load this section'}</p>
      <p className="max-w-sm text-xs leading-5 text-slate-500">{errorMessage(error)}</p>
      {onRetry ? (
        <Button variant="secondary" onClick={onRetry} className="mt-1 !py-1.5 text-xs">
          <RotateCw className="size-3.5" aria-hidden /> Retry
        </Button>
      ) : null}
    </div>
  );
}
