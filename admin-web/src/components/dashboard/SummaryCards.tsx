import { Activity, CheckCircle2, ClipboardCheck, FileWarning, Siren, XCircle } from 'lucide-react';

import type { UrbanStateOverview } from '@/api/types';
import { count } from '@/lib/format';
import { PENDING_INCIDENT, PENDING_WORK, useHighPriority, useOverview, useSevereOpenCount } from '@/data/dashboard';

import { StatTile, type TileState } from './StatTile';

function fromOverview(
  query: ReturnType<typeof useOverview>,
  compute: (overview: UrbanStateOverview) => Extract<TileState, { kind: 'ready' }>,
): TileState {
  if (query.data) return compute(query.data);
  return query.isError ? { kind: 'error' } : { kind: 'loading' };
}

const sum = (counts: Partial<Record<string, number>>, keys: readonly string[]) => keys.reduce((total, key) => total + (counts[key] ?? 0), 0);

export function SummaryCards() {
  const overview = useOverview();
  const severe = useSevereOpenCount();
  const priority = useHighPriority();

  const agentCounts = priority.data?.source === 'agent' ? priority.data.run.level_counts : null;
  const severeState: TileState = severe.data
    ? {
        kind: 'ready',
        value: severe.data.total,
        detail: agentCounts
          ? `Unresolved, by severity · AI ranking: ${agentCounts.CRITICAL ?? 0} critical, ${agentCounts.HIGH ?? 0} high`
          : 'Unresolved, reported critical or high severity',
      }
    : severe.isError
      ? { kind: 'error' }
      : { kind: 'loading' };

  return (
    <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 md:grid-cols-3 2xl:grid-cols-6">
      <StatTile
        label="Total incidents"
        icon={FileWarning}
        state={fromOverview(overview, (o) => ({ kind: 'ready', value: o.incidents.total, detail: `${o.incidents.active} unresolved` }))}
      />
      <StatTile
        label="Pending approvals"
        icon={ClipboardCheck}
        accent="warning"
        state={fromOverview(overview, (o) => {
          const incidents = sum(o.incidents.by_status, PENDING_INCIDENT);
          const works = sum(o.planned_work.by_status, PENDING_WORK);
          return { kind: 'ready', value: incidents + works, detail: `${count(incidents, 'incident report')} · ${count(works, 'planned work', 'planned works')}` };
        })}
      />
      <StatTile label="Critical / high priority" icon={Siren} accent="danger" state={severeState} />
      <StatTile
        label="Ongoing activities"
        icon={Activity}
        state={fromOverview(overview, (o) => {
          const incidents = o.incidents.by_status.IN_PROGRESS ?? 0;
          const works = o.planned_work.by_status.IN_PROGRESS ?? 0;
          return { kind: 'ready', value: incidents + works, detail: `In progress: ${count(incidents, 'incident')} · ${count(works, 'planned work', 'planned works')}` };
        })}
      />
      <StatTile
        label="Completed tasks"
        icon={CheckCircle2}
        accent="success"
        state={{ kind: 'unavailable', reason: 'No task API on the server yet' }}
      />
      <StatTile
        label="Rejected requests"
        icon={XCircle}
        accent="neutral"
        state={fromOverview(overview, (o) => {
          const incidents = o.incidents.by_status.REJECTED ?? 0;
          const works = o.planned_work.by_status.REJECTED ?? 0;
          return { kind: 'ready', value: incidents + works, detail: `${count(incidents, 'incident report')} · ${count(works, 'planned work', 'planned works')}` };
        })}
      />
    </div>
  );
}
