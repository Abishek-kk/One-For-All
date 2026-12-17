/** The server endpoints the console uses. Every list is limited to the caller's scope by the server. */
import { apiRequest } from './client';
import type {
  Incident,
  IncidentLifecycle,
  Page,
  PermissionsResponse,
  PlannedWork,
  PlannedWorkStatus,
  PrioritisationRun,
  PriorityLevel,
  ReadinessResponse,
  Severity,
  UrbanStateOverview,
  UserProfile,
} from './types';

export const serverApi = {
  profile: (token?: string) => apiRequest<UserProfile>('/users/me', { token }),
  permissions: (token?: string) => apiRequest<PermissionsResponse>('/auth/permissions', { token }),
  /** 503 with status not_ready when the database is down: still a readable answer. */
  readiness: () =>
    apiRequest<ReadinessResponse>('/health/ready', { anonymous: true, timeoutMs: 8_000, acceptStatus: [503] }),

  overview: () => apiRequest<UrbanStateOverview>('/urban-state/overview'),

  incidents: (params: {
    lifecycle?: IncidentLifecycle;
    severity?: Severity[];
    limit?: number;
  }) =>
    apiRequest<Page<Incident>>('/incidents', {
      query: { lifecycle: params.lifecycle, severity: params.severity, limit: params.limit ?? 10 },
    }),

  plannedWorks: (params: { status?: PlannedWorkStatus; limit?: number }) =>
    apiRequest<Page<PlannedWork>>('/planned-works', {
      query: { status: params.status, limit: params.limit ?? 10 },
    }),

  /** 404 `not_prioritised` until the central agent has ranked the open incidents once. */
  latestPrioritisation: (params: { level?: PriorityLevel[]; limit?: number }) =>
    apiRequest<PrioritisationRun>('/decision-agent/prioritisations/latest', {
      query: { level: params.level, limit: params.limit ?? 10 },
    }),
};
