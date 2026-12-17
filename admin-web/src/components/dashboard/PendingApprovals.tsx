import { Construction, FileWarning } from 'lucide-react';

import { Badge } from '@/components/ui/Badge';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useApprovalQueue } from '@/data/dashboard';
import { count, formatDateTime, formatRelative } from '@/lib/format';
import { STATUS_LABEL, STATUS_TONE } from '@/lib/status';

import { DepartmentLabel, Reference } from './RecordCells';

export function PendingApprovals({ className = '' }: { className?: string }) {
  const query = useApprovalQueue();
  const data = query.data;

  return (
    <Panel
      title="Pending administrator approvals"
      description={data ? `${count(data.incidentTotal, 'incident report')} · ${count(data.workTotal, 'planned work')} awaiting review` : 'Submissions awaiting review'}
      className={className}
    >
      {query.isPending ? (
        <SkeletonRows rows={4} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : data!.items.length === 0 ? (
        <EmptyState title="Nothing awaiting review">New incident reports and planned-work requests will queue here.</EmptyState>
      ) : (
        <ul className="divide-y divide-slate-100">
          {data!.items.map((item) => {
            const Icon = item.kind === 'incident' ? FileWarning : Construction;
            return (
              <li key={`${item.kind}-${item.id}`} className="flex items-start gap-3 px-4 py-3">
                <span aria-hidden className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                  <Icon className="size-4" strokeWidth={1.75} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{item.title}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="text-xs text-slate-500">{item.kind === 'incident' ? 'Incident report' : 'Planned work'}</span>
                    <Reference value={item.reference} />
                    <DepartmentLabel code={item.department.code} />
                  </div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <Badge tone={STATUS_TONE[item.status]} dot>{STATUS_LABEL[item.status]}</Badge>
                  <time className="text-xs text-slate-500" dateTime={item.submittedAt} title={formatDateTime(item.submittedAt)}>
                    {formatRelative(item.submittedAt)}
                  </time>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
