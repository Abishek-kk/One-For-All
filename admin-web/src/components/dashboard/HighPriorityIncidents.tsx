import { AlertTriangle } from 'lucide-react';

import { Badge } from '@/components/ui/Badge';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useHighPriority } from '@/data/dashboard';
import { formatDateTime, formatRelative } from '@/lib/format';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

import { DepartmentLabel, Reference } from './RecordCells';

export function HighPriorityIncidents({ className = '' }: { className?: string }) {
  const query = useHighPriority();
  const data = query.data;

  const description =
    data?.source === 'agent'
      ? `Central agent ranking · run ${formatRelative(data.run.generated_at)}`
      : data?.source === 'severity'
        ? 'No AI prioritisation run yet · showing unresolved incidents by reported severity'
        : 'Unresolved incidents ranked critical or high';

  return (
    <Panel title="High-priority incidents" description={description} className={className}>
      {query.isPending ? (
        <SkeletonRows rows={4} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : data!.source === 'agent' ? (
        data!.run.items.length === 0 ? (
          <EmptyState title="Nothing ranked critical or high">The latest prioritisation found no critical or high-priority incidents.</EmptyState>
        ) : (
          <ol className="divide-y divide-slate-100">
            {data!.run.items.map((item) => (
              <li key={item.incident.incident_id} className="flex items-start gap-3 px-4 py-3">
                <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded bg-slate-100 text-xs font-semibold tabular-nums text-slate-700" aria-label={`Rank ${item.rank}`}>
                  {item.rank}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <p className="truncate text-sm font-medium text-slate-900">{item.incident.title}</p>
                    {item.needs_assessment ? (
                      <Badge tone="warning">
                        <AlertTriangle className="size-3" aria-hidden /> Needs assessment
                      </Badge>
                    ) : null}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                    <Reference value={item.incident.incident_number} />
                    <DepartmentLabel code={item.incident.department} />
                    <span className="text-xs text-slate-500">{STATUS_LABEL[item.incident.status]}</span>
                  </div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <Badge tone={SEVERITY_TONE[item.priority_level]}>{SEVERITY_LABEL[item.priority_level]}</Badge>
                  <span className="text-xs tabular-nums text-slate-500" title="Relative score, not a probability">
                    Score {Math.round(item.score)}
                  </span>
                </div>
              </li>
            ))}
          </ol>
        )
      ) : data!.source === 'severity' && data!.incidents.items.length === 0 ? (
        <EmptyState title="No critical or high-severity incidents">No unresolved incident is reported as critical or high severity.</EmptyState>
      ) : data!.source === 'severity' ? (
        <ul className="divide-y divide-slate-100">
          {data!.incidents.items.map((incident) => (
            <li key={incident.id} className="flex items-start gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-slate-900">{incident.title}</p>
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                  <Reference value={incident.incident_number} />
                  <DepartmentLabel code={incident.department.code} />
                  <time className="text-xs text-slate-500" dateTime={incident.reported_at} title={formatDateTime(incident.reported_at)}>
                    {formatRelative(incident.reported_at)}
                  </time>
                </div>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                <Badge tone={SEVERITY_TONE[incident.severity]}>{SEVERITY_LABEL[incident.severity]}</Badge>
                <Badge tone={STATUS_TONE[incident.status]} dot>{STATUS_LABEL[incident.status]}</Badge>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}
