import { Badge } from '@/components/ui/Badge';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useRecentIncidents } from '@/data/dashboard';
import { formatDateTime, formatRelative } from '@/lib/format';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

import { DepartmentLabel, Reference } from './RecordCells';

export function RecentIncidents({ className = '' }: { className?: string }) {
  const query = useRecentIncidents();
  const total = query.data?.total;

  return (
    <Panel title="Recent incidents" description={total !== undefined ? `Newest reports first · ${total} in your scope` : 'Newest reports first'} className={className}>
      {query.isPending ? (
        <SkeletonRows rows={5} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : query.data.items.length === 0 ? (
        <EmptyState title="No incidents reported">Incident reports submitted from the mobile app will appear here.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                <th scope="col" className="w-[42%] px-4 py-2 font-medium">Incident</th>
                <th scope="col" className="px-4 py-2 font-medium">Department</th>
                <th scope="col" className="px-4 py-2 font-medium">Severity</th>
                <th scope="col" className="px-4 py-2 font-medium">Status</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Reported</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {query.data.items.map((incident) => (
                <tr key={incident.id} className="hover:bg-slate-50/70">
                  <td className="max-w-0 px-4 py-2.5">
                    <p className="truncate font-medium text-slate-900">{incident.title}</p>
                    <p className="truncate">
                      <Reference value={incident.incident_number} />
                      {incident.location_description ? <span className="text-xs text-slate-500"> · {incident.location_description}</span> : null}
                    </p>
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5"><DepartmentLabel code={incident.department.code} /></td>
                  <td className="px-4 py-2.5"><Badge tone={SEVERITY_TONE[incident.severity]}>{SEVERITY_LABEL[incident.severity]}</Badge></td>
                  <td className="px-4 py-2.5"><Badge tone={STATUS_TONE[incident.status]} dot>{STATUS_LABEL[incident.status]}</Badge></td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-right text-xs text-slate-500">
                    <time dateTime={incident.reported_at} title={formatDateTime(incident.reported_at)}>{formatRelative(incident.reported_at)}</time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
