import { useState } from 'react';

import { DepartmentActivity } from '@/components/charts/DepartmentActivity';
import { ViewToggle } from '@/components/charts/ChartParts';
import { StageBreakdown } from '@/components/charts/StageBreakdown';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState } from '@/components/ui/States';
import { useSession } from '@/auth/useAuth';
import { useOverview } from '@/data/dashboard';
import { INCIDENT_STAGES, WORK_STAGES } from '@/lib/status';

function ChartSkeleton() {
  return (
    <div role="status" aria-label="Loading chart" className="space-y-4">
      {[0, 1, 2].map((index) => (
        <div key={index} className="space-y-2">
          <div className="h-3 w-32 animate-pulse rounded bg-slate-100" />
          <div className="h-5 animate-pulse rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function WorkloadByStage({ className = '' }: { className?: string }) {
  const query = useOverview();
  const [table, setTable] = useState(false);
  const overview = query.data;

  const rows = overview
    ? [
        {
          label: 'Incidents',
          values: INCIDENT_STAGES.map((s) => ({ key: s.key, label: s.label, value: s.statuses.reduce((n, st) => n + (overview.incidents.by_status[st] ?? 0), 0) })),
        },
        {
          label: 'Planned work',
          values: WORK_STAGES.map((s) => ({ key: s.key, label: s.label, value: s.statuses.reduce((n, st) => n + (overview.planned_work.by_status[st] ?? 0), 0) })),
        },
      ]
    : [];

  return (
    <Panel
      title="Workload by stage"
      description="Where records stand in their lifecycle"
      actions={overview ? <ViewToggle table={table} onChange={setTable} /> : null}
      className={className}
      bodyClassName="p-4"
    >
      {query.isPending ? (
        <ChartSkeleton />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} compact />
      ) : overview!.incidents.total + overview!.planned_work.total === 0 ? (
        <EmptyState title="No records yet">Incidents and planned work appear here once they are submitted.</EmptyState>
      ) : (
        <StageBreakdown rows={rows} table={table} />
      )}
    </Panel>
  );
}

export function DepartmentOverview({ className = '' }: { className?: string }) {
  const query = useOverview();
  const { user } = useSession();
  const [table, setTable] = useState(false);
  const overview = query.data;

  const rows =
    overview?.departments.map((row) => ({
      ...row,
      inScope: overview.scope === 'CITY' || row.department.id === user.department?.id,
    })) ?? [];

  return (
    <Panel
      title="Department-wise activity"
      description={overview?.scope === 'DEPARTMENT' ? `Your access covers ${user.department?.name ?? 'your department'}` : 'Open incidents and active planned work, all departments'}
      actions={overview ? <ViewToggle table={table} onChange={setTable} /> : null}
      className={className}
      bodyClassName="p-4"
    >
      {query.isPending ? (
        <ChartSkeleton />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} compact />
      ) : rows.length === 0 ? (
        <EmptyState title="No departments">The server returned no departments.</EmptyState>
      ) : (
        <DepartmentActivity rows={rows} table={table} />
      )}
    </Panel>
  );
}
