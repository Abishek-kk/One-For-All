import type { ReactNode } from 'react';

import type { Tone } from '@/lib/status';

const TONES: Record<Tone, string> = {
  neutral: 'bg-slate-100 text-slate-700 ring-slate-200',
  muted: 'bg-slate-50 text-slate-500 ring-slate-200',
  info: 'bg-brand-50 text-brand-700 ring-brand-100',
  progress: 'bg-sky-50 text-sky-800 ring-sky-200',
  success: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  warning: 'bg-amber-50 text-amber-800 ring-amber-200',
  danger: 'bg-red-50 text-red-800 ring-red-200',
};

const DOTS: Record<Tone, string> = {
  neutral: 'bg-slate-400',
  muted: 'bg-slate-300',
  info: 'bg-brand-600',
  progress: 'bg-sky-600',
  success: 'bg-emerald-600',
  warning: 'bg-amber-500',
  danger: 'bg-red-600',
};

export function Badge({ tone = 'neutral', dot = false, children }: { tone?: Tone; dot?: boolean; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}>
      {dot ? <span aria-hidden className={`size-1.5 rounded-full ${DOTS[tone]}`} /> : null}
      {children}
    </span>
  );
}
