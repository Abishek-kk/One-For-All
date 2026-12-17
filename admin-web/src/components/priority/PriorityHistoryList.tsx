import { ArrowRight, Cpu, Siren, UserCog } from 'lucide-react';

import { useSession } from '@/auth/useAuth';
import { Badge } from '@/components/ui/Badge';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { usePriorityHistory } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';
import { actorLabel } from '@/lib/labels';
import { SEVERITY_LABEL } from '@/lib/status';

/** An incident's priority changes, overrides and escalations, merged in time order (newest first). */
export function PriorityHistoryList({ incidentId }: { incidentId: string }) {
  const { user } = useSession();
  const query = usePriorityHistory(incidentId);
  if (query.isPending) return <SkeletonRows rows={3} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} compact />;

  const events = [
    ...query.data.changes.map((c) => ({
      key: c.change_id,
      at: c.created_at,
      icon: c.change_type === 'COMPUTED' ? Cpu : UserCog,
      title:
        c.change_type === 'COMPUTED'
          ? 'Central agent computed a new level'
          : c.change_type === 'OVERRIDE_SET'
            ? 'Administrator overrode the priority'
            : 'Administrator removed the override',
      who: c.change_type === 'COMPUTED' ? 'Central agent' : actorLabel(c.changed_by, user.id),
      levels: [c.from_level, c.to_level] as const,
      detail: c.reason,
    })),
    ...query.data.escalations.map((e) => ({
      key: e.escalation_id,
      at: e.created_at,
      icon: Siren,
      title: `${e.level === 'EMERGENCY' ? 'Emergency' : 'Urgent'} escalation · ${humanize(e.status)}`,
      who: e.acknowledged_by ? `Acknowledged by ${actorLabel(e.acknowledged_by, user.id)}${e.acknowledged_at ? ` ${formatDateTime(e.acknowledged_at)}` : ''}` : `Raised on ${humanize(e.trigger).toLowerCase()}`,
      levels: [null, null] as const,
      detail: e.rules.map((r) => r.reason).join(' ') + (e.acknowledgement_note ? ` Note: ${e.acknowledgement_note}` : ''),
    })),
  ].sort((a, b) => b.at.localeCompare(a.at));

  if (!events.length) return <EmptyState title="No priority history yet">Changes appear once the incident has been prioritised.</EmptyState>;

  return (
    <ol className="divide-y divide-slate-100">
      {events.map((e) => (
        <li key={e.key} className="flex gap-3 px-4 py-3">
          <e.icon className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden />
          <div className="min-w-0 flex-1 text-sm">
            <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">
              {e.title}
              {e.levels[1] ? (
                <span className="flex items-center gap-1 text-xs font-normal">
                  {e.levels[0] ? <Badge tone="muted">{SEVERITY_LABEL[e.levels[0]]}</Badge> : null}
                  {e.levels[0] ? <ArrowRight className="size-3 text-slate-400" aria-hidden /> : null}
                  <Badge tone="neutral">{SEVERITY_LABEL[e.levels[1]]}</Badge>
                </span>
              ) : null}
            </p>
            <p className="mt-0.5 text-xs text-slate-600">{e.detail}</p>
            <p className="mt-0.5 text-xs text-slate-500">
              {e.who} · <time dateTime={e.at}>{formatDateTime(e.at)}</time>
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
