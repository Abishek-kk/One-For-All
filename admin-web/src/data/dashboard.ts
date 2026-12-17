/**
 * Dashboard data. Each section has its own query, so one failing endpoint never blanks the
 * whole page. In a demo session the same functions return the labelled demo data instead;
 * the two are never mixed.
 */
import { useQuery } from '@tanstack/react-query';

import { ApiError } from '@/api/apiError';
import { serverApi } from '@/api/endpoints';
import type { DepartmentRef, Incident, IncidentStatus, Page, PlannedWork, PlannedWorkStatus, PrioritisationRun, Severity, UrbanStateOverview } from '@/api/types';
import { useSession } from '@/auth/useAuth';
import type { SessionMode } from '@/auth/types';
import { demoIncidents, demoOverview, demoPlannedWorks, demoPrioritisation } from '@/demo/demoData';

const REFETCH_MS = 60_000;
const SEVERE: Severity[] = ['CRITICAL', 'HIGH'];

export const PENDING_INCIDENT: IncidentStatus[] = ['REPORTED', 'UNDER_REVIEW'];
export const PENDING_WORK: PlannedWorkStatus[] = ['PENDING', 'UNDER_REVIEW'];
const UNRESOLVED: IncidentStatus[] = ['REPORTED', 'UNDER_REVIEW', 'VERIFIED', 'ANALYZING', 'PLAN_PENDING', 'APPROVED', 'IN_PROGRESS'];

const demoDelay = <T,>(value: T) => new Promise<T>((resolve) => setTimeout(() => resolve(value), 350));

function page<T>(items: T[], limit: number): Page<T> {
  return { items: items.slice(0, limit), total: items.length, limit, offset: 0 };
}

/** One entry of the approvals queue: an incident report or a planned-work request. */
export interface ApprovalItem {
  kind: 'incident' | 'planned_work';
  id: string;
  reference: string;
  title: string;
  department: DepartmentRef;
  status: IncidentStatus | PlannedWorkStatus;
  submittedAt: string;
}

export interface ApprovalQueue {
  items: ApprovalItem[];
  incidentTotal: number;
  workTotal: number;
}

export type HighPriority =
  | { source: 'agent'; run: PrioritisationRun }
  /** No prioritisation has been run yet: unresolved incidents by reported severity. */
  | { source: 'severity'; incidents: Page<Incident> };

const fromIncident = (i: Incident): ApprovalItem => ({
  kind: 'incident',
  id: i.id,
  reference: i.incident_number,
  title: i.title,
  department: i.department,
  status: i.status,
  submittedAt: i.reported_at,
});

const fromWork = (w: PlannedWork): ApprovalItem => ({
  kind: 'planned_work',
  id: w.id,
  reference: w.work_number,
  title: w.title,
  department: w.department,
  status: w.status,
  submittedAt: w.created_at,
});

function source(mode: SessionMode) {
  if (mode === 'demo') {
    return {
      overview: () => demoDelay(demoOverview()),
      recentIncidents: (limit: number) => demoDelay(page(demoIncidents, limit)),
      severeOpen: (limit: number) =>
        demoDelay(page(demoIncidents.filter((i) => UNRESOLVED.includes(i.status) && SEVERE.includes(i.severity)), limit)),
      highPriority: async (limit: number): Promise<HighPriority> => {
        const run = demoPrioritisation();
        return demoDelay({ source: 'agent', run: { ...run, items: run.items.slice(0, limit) } });
      },
      approvals: async (limit: number): Promise<ApprovalQueue> => {
        const incidents = demoIncidents.filter((i) => PENDING_INCIDENT.includes(i.status));
        const works = demoPlannedWorks.filter((w) => PENDING_WORK.includes(w.status));
        return demoDelay(queue(page(incidents, limit), [page(works, limit)], limit));
      },
    };
  }
  return {
    overview: () => serverApi.overview(),
    recentIncidents: (limit: number) => serverApi.incidents({ limit }),
    severeOpen: (limit: number) => serverApi.incidents({ lifecycle: 'UNRESOLVED', severity: SEVERE, limit }),
    highPriority: async (limit: number): Promise<HighPriority> => {
      try {
        return { source: 'agent', run: await serverApi.latestPrioritisation({ level: ['CRITICAL', 'HIGH'], limit }) };
      } catch (error) {
        if (error instanceof ApiError && error.serverCode === 'not_prioritised') {
          return { source: 'severity', incidents: await serverApi.incidents({ lifecycle: 'UNRESOLVED', severity: SEVERE, limit }) };
        }
        throw error;
      }
    },
    approvals: async (limit: number): Promise<ApprovalQueue> => {
      // /planned-works filters on one status at a time.
      const [incidents, ...works] = await Promise.all([
        serverApi.incidents({ lifecycle: 'PENDING', limit }),
        ...PENDING_WORK.map((status) => serverApi.plannedWorks({ status, limit })),
      ]);
      return queue(incidents, works, limit);
    },
  };
}

function queue(incidents: Page<Incident>, works: Page<PlannedWork>[], limit: number): ApprovalQueue {
  const items = [...incidents.items.map(fromIncident), ...works.flatMap((p) => p.items.map(fromWork))]
    .sort((a, b) => b.submittedAt.localeCompare(a.submittedAt))
    .slice(0, limit);
  return { items, incidentTotal: incidents.total, workTotal: works.reduce((sum, p) => sum + p.total, 0) };
}

function useSectionQuery<T>(name: string, fetcher: (s: ReturnType<typeof source>) => Promise<T>) {
  const { mode, user } = useSession();
  return useQuery({
    queryKey: ['dashboard', mode, user.id, name],
    queryFn: () => fetcher(source(mode)),
    refetchInterval: REFETCH_MS,
  });
}

export const useOverview = () => useSectionQuery<UrbanStateOverview>('overview', (s) => s.overview());
export const useRecentIncidents = () => useSectionQuery('recent', (s) => s.recentIncidents(6));
export const useSevereOpenCount = () => useSectionQuery('severe-count', (s) => s.severeOpen(1));
export const useHighPriority = () => useSectionQuery('high-priority', (s) => s.highPriority(6));
export const useApprovalQueue = () => useSectionQuery('approvals', (s) => s.approvals(6));

/** Database readiness of a live server (no sign-in needed). Demo sessions have no server. */
export function useServerReadiness() {
  const { mode } = useSession();
  return useQuery({
    queryKey: ['readiness'],
    queryFn: () => serverApi.readiness(),
    enabled: mode === 'live',
    refetchInterval: REFETCH_MS,
    retry: false,
  });
}
