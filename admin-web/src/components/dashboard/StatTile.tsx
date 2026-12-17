import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';

import { formatNumber } from '@/lib/format';

type Accent = 'brand' | 'danger' | 'warning' | 'success' | 'neutral';

const ACCENTS: Record<Accent, string> = {
  brand: 'bg-brand-50 text-brand-700',
  danger: 'bg-red-50 text-red-700',
  warning: 'bg-amber-50 text-amber-700',
  success: 'bg-emerald-50 text-emerald-700',
  neutral: 'bg-slate-100 text-slate-600',
};

export type TileState =
  | { kind: 'loading' }
  | { kind: 'error' }
  /** The server has no endpoint for this figure yet. */
  | { kind: 'unavailable'; reason: string }
  | { kind: 'ready'; value: number; detail?: ReactNode };

export function StatTile({ label, icon: Icon, accent = 'brand', state }: { label: string; icon: LucideIcon; accent?: Accent; state: TileState }) {
  return (
    <div className="flex flex-col rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-slate-600">{label}</p>
        <span aria-hidden className={`flex size-7 shrink-0 items-center justify-center rounded-md ${ACCENTS[accent]}`}>
          <Icon className="size-4" strokeWidth={1.75} />
        </span>
      </div>
      <div className="mt-2 min-h-[3.25rem]">
        {state.kind === 'loading' ? (
          <div role="status" aria-label={`Loading ${label}`} className="space-y-2 pt-1">
            <div className="h-6 w-14 animate-pulse rounded bg-slate-100" />
            <div className="h-3 w-24 animate-pulse rounded bg-slate-100" />
          </div>
        ) : state.kind === 'ready' ? (
          <>
            <p className="text-2xl font-semibold tabular-nums tracking-tight text-slate-900">{formatNumber(state.value)}</p>
            {state.detail ? <p className="mt-0.5 text-xs leading-4 text-slate-500">{state.detail}</p> : null}
          </>
        ) : (
          <>
            <p className="text-2xl font-semibold text-slate-300" aria-hidden>
              —
            </p>
            <p className="mt-0.5 text-xs leading-4 text-slate-500">{state.kind === 'error' ? 'Could not load' : state.reason}</p>
          </>
        )}
      </div>
    </div>
  );
}
