import { CheckCircle2, CircleDashed, Lock } from 'lucide-react';

import { hasPermission, useSession } from '@/auth/useAuth';
import { Badge } from '@/components/ui/Badge';
import type { NavItem } from '@/navigation';

/** A section planned for a later phase: what it will do, and what the server offers for it. */
export function PlaceholderPage({ item }: { item: NavItem }) {
  const { user } = useSession();
  const allowed = hasPermission(user, item.permission);

  return (
    <div className="mx-auto max-w-3xl">
      <div className="rounded-lg border border-slate-200 bg-white shadow-xs">
        <div className="flex items-start gap-4 border-b border-slate-100 p-6">
          <span aria-hidden className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
            <item.icon className="size-5" strokeWidth={1.75} />
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">{item.label}</h2>
              <Badge tone="neutral">Coming in a later phase</Badge>
            </div>
            <p className="mt-1 text-sm text-slate-600">{item.summary}</p>
          </div>
        </div>

        {allowed ? null : (
          <div className="flex gap-3 border-b border-slate-100 bg-slate-50 px-6 py-4 text-sm text-slate-700">
            <Lock className="mt-0.5 size-4 shrink-0 text-slate-500" aria-hidden />
            <p>
              Your role ({user.roleName}) does not include this section. It needs the <code className="font-mono text-xs">{item.permission}</code>{' '}
              permission, which the server grants to central administrators.
            </p>
          </div>
        )}

        {item.backend ? (
          <div className="grid gap-6 p-6 sm:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Server endpoints ready</h3>
              {item.backend.available.length ? (
                <ul className="mt-2 space-y-1.5">
                  {item.backend.available.map((endpoint) => (
                    <li key={endpoint} className="flex items-start gap-2 text-xs text-slate-700">
                      <CheckCircle2 className="mt-px size-3.5 shrink-0 text-emerald-600" aria-hidden />
                      <code className="font-mono">{endpoint}</code>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-slate-500">None yet.</p>
              )}
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Still needed on the server</h3>
              {item.backend.missing.length ? (
                <ul className="mt-2 space-y-1.5">
                  {item.backend.missing.map((gap) => (
                    <li key={gap} className="flex items-start gap-2 text-xs text-slate-700">
                      <CircleDashed className="mt-px size-3.5 shrink-0 text-amber-600" aria-hidden />
                      {gap}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-slate-500">Nothing: only the console pages remain.</p>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
