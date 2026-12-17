import { useIsFetching, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';

import { useSession } from '@/auth/useAuth';
import { DepartmentOverview, WorkloadByStage } from '@/components/dashboard/ActivityCharts';
import { HighPriorityIncidents } from '@/components/dashboard/HighPriorityIncidents';
import { PendingApprovals } from '@/components/dashboard/PendingApprovals';
import { RecentIncidents } from '@/components/dashboard/RecentIncidents';
import { SummaryCards } from '@/components/dashboard/SummaryCards';
import { TaskUpdates } from '@/components/dashboard/TaskUpdates';
import { Button } from '@/components/ui/Button';
import { useOverview } from '@/data/dashboard';
import { formatTime } from '@/lib/format';

export function DashboardPage() {
  const { user, mode } = useSession();
  const queryClient = useQueryClient();
  const fetching = useIsFetching({ queryKey: ['dashboard'] }) > 0;
  const overview = useOverview();

  const refresh = () => {
    void queryClient.refetchQueries({ queryKey: ['dashboard'] });
    void queryClient.refetchQueries({ queryKey: ['readiness'] });
  };

  return (
    <div className="mx-auto max-w-[1600px] space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-slate-500">
            {user.scope === 'CITY' ? 'City-wide overview · all departments' : `${user.department?.name ?? 'Department'} overview`}
          </p>
          <h2 className="mt-0.5 text-xl font-semibold tracking-tight text-slate-900">Operations overview</h2>
        </div>
        <div className="flex items-center gap-3">
          <p className="text-xs text-slate-500" aria-live="polite">
            {fetching
              ? 'Updating…'
              : overview.dataUpdatedAt
                ? `${mode === 'demo' ? 'Demo data' : 'Updated'} ${formatTime(overview.dataUpdatedAt)} · refreshes every minute`
                : null}
          </p>
          <Button onClick={refresh} disabled={fetching}>
            <RefreshCw className={`size-4 ${fetching ? 'animate-spin' : ''}`} aria-hidden /> Refresh
          </Button>
        </div>
      </div>

      <SummaryCards />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <HighPriorityIncidents className="xl:col-span-2" />
        <PendingApprovals />
        <RecentIncidents className="xl:col-span-2" />
        <WorkloadByStage />
        <DepartmentOverview className="xl:col-span-2" />
        <TaskUpdates />
      </div>

      {overview.data?.notes.length ? (
        <aside className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs leading-5 text-slate-500">
          <p className="mb-1 font-medium text-slate-700">Data notes from the server</p>
          <ul className="list-disc space-y-0.5 pl-4">
            {overview.data.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </aside>
      ) : null}
    </div>
  );
}
