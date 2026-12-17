import { ChevronLeft, ChevronRight, CircleDashed, FlaskConical, Info, ShieldAlert, TriangleAlert } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

import { hasPermission, useSession } from '@/auth/useAuth';
import type { Permission } from '@/api/types';
import { formatNumber } from '@/lib/format';

import { Button } from './Button';

export function PageHeader({ title, description, actions, back }: { title: string; description?: ReactNode; actions?: ReactNode; back?: { to: string; label: string } }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {back ? (
          <Link to={back.to} className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">
            <ChevronLeft className="size-3.5" aria-hidden /> {back.label}
          </Link>
        ) : null}
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h2>
        {description ? <div className="mt-0.5 text-sm text-slate-500">{description}</div> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

const NOTICE = {
  info: { box: 'border-brand-100 bg-brand-50 text-brand-900', icon: Info },
  warning: { box: 'border-amber-200 bg-amber-50 text-amber-900', icon: TriangleAlert },
  danger: { box: 'border-red-200 bg-red-50 text-red-900', icon: ShieldAlert },
  missing: { box: 'border-slate-300 border-dashed bg-white text-slate-700', icon: CircleDashed },
};

/** A callout. `missing` marks something the Urban ATC server does not offer yet. */
export function Notice({ tone = 'info', title, children }: { tone?: keyof typeof NOTICE; title?: string; children?: ReactNode }) {
  const { box, icon: Icon } = NOTICE[tone];
  return (
    <div role="note" className={`flex gap-3 rounded-lg border px-4 py-3 text-sm ${box}`}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0 space-y-1 leading-6">
        {title ? <p className="font-semibold">{title}</p> : null}
        {children ? <div className="text-[13px] leading-5 opacity-90">{children}</div> : null}
      </div>
    </div>
  );
}

/** A feature the server has no endpoint for. Names the missing endpoint instead of pretending. */
export function MissingEndpoint({ feature, endpoints, children }: { feature: string; endpoints: string[]; children?: ReactNode }) {
  return (
    <Notice tone="missing" title={`${feature}: not available on the Urban ATC server yet`}>
      {children}
      <ul className="mt-1 space-y-0.5">
        {endpoints.map((e) => (
          <li key={e}>
            Missing: <code className="font-mono text-xs">{e}</code>
          </li>
        ))}
      </ul>
    </Notice>
  );
}

/**
 * Phase 2 pages read the central agent's stored results. The demo preview has no server and no
 * AI output, and the console never invents one, so these pages say so in a demo session.
 */
export function ServerOnly({ children }: { children: ReactNode }) {
  const { mode } = useSession();
  if (mode === 'live') return <>{children}</>;
  return (
    <div className="mx-auto max-w-2xl pt-6">
      <Notice tone="warning" title="This page needs the Urban ATC server">
        The demo preview covers the dashboard only. This page shows records, AI analyses and decisions stored on the Urban ATC server,
        and the console never fills them with invented data. Sign in to a running server to use it.
        <span className="mt-2 flex items-center gap-1.5 text-xs">
          <FlaskConical className="size-3.5" aria-hidden /> Demo preview session
        </span>
      </Notice>
    </div>
  );
}

/** Content for administrators whose role includes `permission`; a clear explanation otherwise. */
export function RequirePermission({ permission, children }: { permission: Permission; children: ReactNode }) {
  const { user } = useSession();
  if (hasPermission(user, permission)) return <>{children}</>;
  return (
    <div className="mx-auto max-w-2xl pt-6">
      <Notice tone="warning" title="Not included in your role">
        Your role ({user.roleName}) does not include this page. It needs the <code className="font-mono text-xs">{permission}</code>{' '}
        permission, which the server grants by role.
      </Notice>
    </div>
  );
}

export function Pagination({ total, limit, offset, onChange }: { total: number; limit: number; offset: number; onChange: (offset: number) => void }) {
  if (total <= limit && offset === 0) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.max(1, Math.ceil(total / limit));
  return (
    <nav aria-label="Pagination" className="flex items-center justify-between gap-3 border-t border-slate-100 px-4 py-2.5 text-xs text-slate-600">
      <span>
        {formatNumber(Math.min(offset + 1, total))}–{formatNumber(Math.min(offset + limit, total))} of {formatNumber(total)}
      </span>
      <span className="flex items-center gap-2">
        <Button className="!px-2 !py-1" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))} aria-label="Previous page">
          <ChevronLeft className="size-4" aria-hidden />
        </Button>
        <span className="tabular-nums">
          Page {page} of {pages}
        </span>
        <Button className="!px-2 !py-1" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)} aria-label="Next page">
          <ChevronRight className="size-4" aria-hidden />
        </Button>
      </span>
    </nav>
  );
}

/** A labelled key-value list. */
export function Facts({ items, columns = 2 }: { items: [string, ReactNode][]; columns?: 1 | 2 | 3 }) {
  const grid = { 1: '', 2: 'sm:grid-cols-2', 3: 'sm:grid-cols-2 lg:grid-cols-3' }[columns];
  return (
    <dl className={`grid gap-x-6 gap-y-3 ${grid}`}>
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs font-medium text-slate-500">{label}</dt>
          <dd className="mt-0.5 break-words text-sm text-slate-900">{value ?? <span className="text-slate-400">Not recorded</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A plain bulleted list of server-provided strings, or nothing when empty. */
export function Bullets({ items, className = '' }: { items: string[] | undefined; className?: string }) {
  if (!items?.length) return null;
  return (
    <ul className={`list-disc space-y-1 pl-5 text-sm text-slate-700 ${className}`}>
      {items.map((item, i) => (
        <li key={`${i}-${item.slice(0, 24)}`}>{item}</li>
      ))}
    </ul>
  );
}
