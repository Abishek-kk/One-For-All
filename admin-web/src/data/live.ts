/**
 * Queries and mutations for the Phase 2 pages. Live sessions only: these pages show what the
 * Urban ATC server stored (records, the central agent's analyses, priorities and plans) and
 * have no demo data. A "nothing has been run yet" answer becomes `null`, never a made-up result.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import type { PlanSummary, PriorityEntry } from '@/api/aiTypes';
import { ApiError } from '@/api/apiError';
import { serverApi, type IncidentQuery } from '@/api/endpoints';
import type { DepartmentRef, PlannedWorkStatus, PriorityLevel } from '@/api/types';
import { useSession } from '@/auth/useAuth';

type Api = typeof serverApi;

/** Keys start with 'live' and the user, so a mutation can refresh everything it may affect. */
function useLiveQuery<T>(key: unknown[], fn: (api: Api) => Promise<T>, options: { enabled?: boolean; refetchInterval?: number | false | ((data: T | undefined) => number | false) } = {}) {
  const { user, mode } = useSession();
  const { refetchInterval } = options;
  return useQuery({
    queryKey: ['live', user.id, ...key],
    queryFn: () => fn(serverApi),
    enabled: mode === 'live' && (options.enabled ?? true),
    refetchInterval: typeof refetchInterval === 'function' ? (query) => refetchInterval(query.state.data) : refetchInterval,
  });
}

/** `null` instead of an error when the server says the result does not exist yet. */
async function orNull<T>(request: Promise<T>, codes: string[] = []): Promise<T | null> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError && error.code === 'not_found' && (codes.length === 0 || codes.includes(error.serverCode ?? ''))) return null;
    throw error;
  }
}

// ------------------------------------------------------------------ records

export const useIncidentRecords = (query: IncidentQuery & { sort?: 'newest' | 'oldest' | 'severity' }) =>
  useLiveQuery(['incidents', query], (api) => api.incidentsWithAnalysis(query));

/** subject (incident or planned work) ID -> its most recently changed action plan (first 200). */
export function usePlanLookup() {
  const query = useLiveQuery(['plans', 'lookup'], (api) => api.plans({ limit: 200 }));
  const lookup = new Map<string, PlanSummary>();
  query.data?.items.forEach((plan) => {
    if (!lookup.has(plan.subject.id)) lookup.set(plan.subject.id, plan);
  });
  const truncated = Boolean(query.data && query.data.total > query.data.items.length);
  return { ...query, lookup, truncated };
}

export const usePlannedWorkRecords = (query: { status?: PlannedWorkStatus; department_id?: string; limit: number; offset: number }) =>
  useLiveQuery(['planned-works', query], (api) => api.plannedWorks(query));

/** Department IDs (planned-work filters need IDs) from the overview, which lists the caller's departments. */
export function useDepartments() {
  return useLiveQuery(['departments'], async (api) => (await api.overview()).departments.map((d) => d.department as DepartmentRef));
}

/** The latest prioritisation, or null when the central agent has not ranked incidents yet. */
export const useLatestRun = (params: { level?: PriorityLevel[]; needs_assessment?: boolean; limit: number; offset: number }) =>
  useLiveQuery(['priority-run', params], (api) => orNull(api.latestPrioritisationFull(params), ['not_prioritised']));

/** incident ID -> its entry in the latest prioritisation (the first 200 ranks). */
export function usePriorityLookup() {
  const query = useLatestRun({ limit: 200, offset: 0 });
  const lookup = new Map<string, PriorityEntry>();
  query.data?.items.forEach((item) => lookup.set(item.incident.incident_id, item));
  // Past the first 200 ranks a missing entry means "not loaded", not "not prioritised".
  const truncated = Boolean(query.data && query.data.total > query.data.items.length);
  return { ...query, lookup, run: query.data, truncated };
}

// ------------------------------------------------------------------ one incident

export const useIncident = (id: string) => useLiveQuery(['incident', id], (api) => api.incident(id), { enabled: id !== '' });

/** Polls while the automatic analysis of a new incident is still running. */
export const useIncidentAnalysis = (id: string) =>
  useLiveQuery(['analysis', id], (api) => api.incidentAnalysis(id), {
    refetchInterval: (data) => (data?.state === 'PENDING' ? (data.poll_after_seconds ?? 5) * 1000 : false),
  });

export const usePriorityExplanation = (id: string, includeAi: boolean, enabled = true) =>
  useLiveQuery(['priority-explanation', id, includeAi], (api) => orNull(api.priorityExplanation(id, includeAi), ['not_prioritised']), { enabled });

export const usePriorityHistory = (id: string, enabled = true) => useLiveQuery(['priority-history', id], (api) => api.priorityHistory(id), { enabled });

export const useCoordination = (incidentId: string) => useLiveQuery(['coordination', incidentId], (api) => orNull(api.coordination(incidentId)));

// ------------------------------------------------------------------ plans, escalations, coordination

export const usePlans = (params: Parameters<Api['plans']>[0]) => useLiveQuery(['plans', params], (api) => api.plans(params));
export const usePlan = (id: string) => useLiveQuery(['plan', id], (api) => api.plan(id));

export const useTasks = (params: Parameters<Api['tasks']>[0]) =>
  useLiveQuery(['tasks', params], (api) => api.tasks(params), { refetchInterval: 30_000 });
export const useTaskUpdates = (id: string | null) =>
  useLiveQuery(['task-updates', id], (api) => api.taskUpdates(id!), { enabled: id !== null });
export const useFieldWorkers = (department?: Parameters<Api['fieldWorkers']>[0]) =>
  useLiveQuery(['field-workers', department], (api) => api.fieldWorkers(department));
export const useAuditLogs = (params: Parameters<Api['auditLogs']>[0]) =>
  useLiveQuery(['audit-logs', params], (api) => api.auditLogs(params), { refetchInterval: 30_000 });
export const useUserSummary = (id: string | null | undefined) =>
  useLiveQuery(['user', id], (api) => api.user(id!), { enabled: Boolean(id) });
export const useMyProfile = () => useLiveQuery(['my-profile'], (api) => api.profile());
export const useManagedUsers = (params: Parameters<Api['managedUsers']>[0]) =>
  useLiveQuery(['managed-users', params], (api) => api.managedUsers(params));
export const useManagedDepartments = () => useLiveQuery(['managed-departments'], (api) => api.managedDepartments());
export const useAuditFacets = () => useLiveQuery(['audit-facets'], (api) => api.auditFacets());
export const usePlanHistory = (id: string) => useLiveQuery(['plan-history', id], (api) => api.planHistory(id));
export const useEmergencies = (status: ('OPEN' | 'ACKNOWLEDGED' | 'SUPERSEDED')[] = ['OPEN']) =>
  useLiveQuery(['emergencies', status], (api) => api.emergencies({ status }), { refetchInterval: 60_000 });
export const useCoordinations = (params: Parameters<Api['coordinations']>[0]) => useLiveQuery(['coordinations', params], (api) => api.coordinations(params));
export const useConflicts = (params: Parameters<Api['conflicts']>[0]) => useLiveQuery(['conflicts', params], (api) => api.conflicts(params));

export const usePlannedWork = (id: string) => useLiveQuery(['planned-work', id], (api) => api.plannedWork(id));
export const usePlannedWorkDecision = (id: string) =>
  useLiveQuery(['work-decision', id], async (api) => {
    const latest = (await api.plannedWorkDecisions(id)).items[0];
    return latest ? api.decision(latest.decision_id) : null;
  });

// ------------------------------------------------------------------ mutations

/**
 * A server action (a decision, an override, an agent run). On success every live query and the
 * dashboard refresh, so the page shows what the server now records rather than a local guess.
 */
export function useServerAction<TArgs, TResult>(fn: (args: TArgs) => Promise<TResult>, onDone?: (result: TResult) => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async (result) => {
      await Promise.all([queryClient.invalidateQueries({ queryKey: ['live'] }), queryClient.invalidateQueries({ queryKey: ['dashboard'] })]);
      onDone?.(result);
    },
  });
}
