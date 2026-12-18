/** The server endpoints the console uses. Every list is limited to the caller's scope by the server. */
import type {
  AnalysisHistoryItem,
  AnalysisResponse,
  DecisionHistoryItem,
  AnalysisReviewStatus,
  ConflictOut,
  ConflictResolution,
  ConflictStatus,
  CoordinationOut,
  CoordinationSummary,
  DecisionResponse,
  EmergencyList,
  EscalationOut,
  IncidentAnalysisStatus,
  IncidentCategory,
  IncidentMarker,
  Listing,
  MultiIncidentItem,
  PlanHistory,
  PlanModification,
  PlanOut,
  PlanSummary,
  ActionPlanStatus,
  PrioritisationRunFull,
  PriorityExplanation,
  PriorityHistory,
  PriorityOverrideOut,
  UrbanEntity,
} from './aiTypes';
import { apiRequest } from './client';
import type {
  DepartmentCode,
  Incident,
  IncidentLifecycle,
  IncidentStatus,
  Page,
  PermissionsResponse,
  PlannedWork,
  PlannedWorkStatus,
  PrioritisationRun,
  PriorityLevel,
  ReadinessResponse,
  FieldTask,
  FieldWorker,
  TaskStatus,
  TaskUpdate,
  Severity,
  UrbanStateOverview,
  UserProfile,
  AuditEntry,
  AuditFacets,
  AuditQuery,
  UserSummary,
  DepartmentUpdateBody,
  ManagedDepartment,
  ManagedUser,
  RoleCode,
  UserCreateBody,
  UserUpdateBody,
} from './types';

/** GET /incidents filters (backend/app/api/deps.py `incident_filters`). */
export interface IncidentQuery {
  lifecycle?: IncidentLifecycle;
  status?: IncidentStatus[];
  department?: DepartmentCode[];
  severity?: Severity[];
  /** YYYY-MM-DD or ISO date-time. */
  reported_from?: string;
  reported_to?: string;
  limit?: number;
  offset?: number;
}

export const serverApi = {
  profile: (token?: string) => apiRequest<UserProfile>('/users/me', { token }),
  // ---------------------------------------------------------- settings
  changeMyPassword: (current_password: string, new_password: string) =>
    apiRequest<void>('/users/me/password', { method: 'POST', body: { current_password, new_password } }),
  managedUsers: (params: { q?: string; role?: RoleCode; department?: DepartmentCode; active?: boolean; limit?: number; offset?: number }) =>
    apiRequest<Listing<ManagedUser>>('/admin/users', { query: { ...params } }),
  createUser: (body: UserCreateBody) => apiRequest<ManagedUser>('/admin/users', { method: 'POST', body }),
  updateUser: (id: string, body: UserUpdateBody) => apiRequest<ManagedUser>(`/admin/users/${id}`, { method: 'PATCH', body }),
  resetUserPassword: (id: string, new_password: string) =>
    apiRequest<ManagedUser>(`/admin/users/${id}/password`, { method: 'POST', body: { new_password } }),
  managedDepartments: () => apiRequest<ManagedDepartment[]>('/admin/departments'),
  updateDepartment: (id: string, body: DepartmentUpdateBody) =>
    apiRequest<ManagedDepartment>(`/admin/departments/${id}`, { method: 'PATCH', body }),
  /** Another user's name, employee ID, role and department; email and phone only when in scope. */
  user: (id: string) => apiRequest<UserSummary>(`/users/${id}`),
  permissions: (token?: string) => apiRequest<PermissionsResponse>('/auth/permissions', { token }),
  /** 503 with status not_ready when the database is down: still a readable answer. */
  readiness: () =>
    apiRequest<ReadinessResponse>('/health/ready', { anonymous: true, timeoutMs: 8_000, acceptStatus: [503] }),

  overview: () => apiRequest<UrbanStateOverview>('/urban-state/overview'),

  incidents: (params: IncidentQuery) =>
    apiRequest<Page<Incident>>('/incidents', { query: { ...params, limit: params.limit ?? 10 } }),
  /** The same filters as GET /incidents, with each incident's AI analysis state and latest decision. */
  incidentsWithAnalysis: (params: IncidentQuery & { sort?: 'newest' | 'oldest' | 'severity' }) =>
    apiRequest<Listing<MultiIncidentItem>>('/decision-agent/incidents', { query: { ...params } }),
  incident: (id: string) => apiRequest<Incident>(`/incidents/${id}`),
  /** Allowed transitions are enforced by the server (409 otherwise). The note goes to the audit log. */
  setIncidentStatus: (id: string, status: IncidentStatus, note?: string) =>
    apiRequest<Incident>(`/incidents/${id}/status`, { method: 'PATCH', body: { status, note: note || null } }),

  plannedWorks: (params: { status?: PlannedWorkStatus; department_id?: string; limit?: number; offset?: number }) =>
    apiRequest<Page<PlannedWork>>('/planned-works', { query: { ...params, limit: params.limit ?? 10 } }),
  plannedWork: (id: string) => apiRequest<PlannedWork>(`/planned-works/${id}`),
  setPlannedWorkStatus: (id: string, status: PlannedWorkStatus, note?: string) =>
    apiRequest<PlannedWork>(`/planned-works/${id}/status`, { method: 'PATCH', body: { status, note: note || null } }),

  // ---------------------------------------------------------- incident intelligence (AI analysis)

  /** The latest analysis and central-agent decision visible to the caller, or the analysis state. */
  incidentAnalysis: (id: string) => apiRequest<IncidentAnalysisStatus>(`/intelligence/incidents/${id}/analysis`),
  analyzeIncident: (id: string) =>
    apiRequest<AnalysisResponse>(`/intelligence/incidents/${id}/analyze`, { method: 'POST', timeoutMs: 90_000 }),
  analysisHistory: (id: string) =>
    apiRequest<Listing<AnalysisHistoryItem>>(`/intelligence/incidents/${id}/analyses`, { query: { limit: 100 } }),
  decisionHistory: (id: string) =>
    apiRequest<Listing<DecisionHistoryItem>>(`/decision-agent/incidents/${id}/decisions`, { query: { limit: 100 } }),
  reviewAnalysis: (analysisId: string, body: { decision: Exclude<AnalysisReviewStatus, 'PENDING_REVIEW'>; corrected_category?: IncidentCategory | null; notes?: string | null }) =>
    apiRequest<AnalysisResponse>(`/intelligence/analyses/${analysisId}/review`, { method: 'POST', body }),

  // ---------------------------------------------------------- central decision agent

  decideIncident: (id: string) =>
    apiRequest<DecisionResponse>(`/decision-agent/incidents/${id}/decide`, { method: 'POST', timeoutMs: 90_000 }),
  analyzePlannedWork: (id: string) =>
    apiRequest<DecisionResponse>(`/decision-agent/planned-works/${id}/analyze`, { method: 'POST', timeoutMs: 90_000 }),
  decision: (id: string) => apiRequest<DecisionResponse>(`/decision-agent/decisions/${id}`),
  plannedWorkDecisions: (id: string) =>
    apiRequest<Listing<{ decision_id: string; generated_at: string; summary: string }>>(`/decision-agent/planned-works/${id}/decisions`, { query: { limit: 1 } }),

  /** 404 `not_prioritised` until the central agent has ranked the open incidents once. */
  latestPrioritisation: (params: { level?: PriorityLevel[]; limit?: number }) =>
    apiRequest<PrioritisationRun>('/decision-agent/prioritisations/latest', {
      query: { level: params.level, limit: params.limit ?? 10 },
    }),
  latestPrioritisationFull: (params: { level?: PriorityLevel[]; needs_assessment?: boolean; limit?: number; offset?: number }) =>
    apiRequest<PrioritisationRunFull>('/decision-agent/prioritisations/latest', { query: { ...params } }),
  runPrioritisation: () =>
    apiRequest<PrioritisationRunFull>('/decision-agent/prioritisations', { method: 'POST', query: { limit: 1 }, timeoutMs: 120_000 }),
  /** 404 `not_prioritised` when the incident is not in a prioritisation yet. With include_ai the
   * agent asks Gemini to explain the evidence (labelled AI-generated; never changes the level). */
  priorityExplanation: (id: string, includeAi: boolean) =>
    apiRequest<PriorityExplanation>(`/decision-agent/incidents/${id}/priority-explanation`, {
      query: { include_ai: includeAi },
      timeoutMs: includeAi ? 90_000 : undefined,
    }),
  priorityHistory: (id: string) => apiRequest<PriorityHistory>(`/decision-agent/incidents/${id}/priority-history`, { query: { limit: 50 } }),
  overridePriority: (id: string, priority_level: PriorityLevel, reason: string) =>
    apiRequest<PriorityOverrideOut>(`/decision-agent/incidents/${id}/priority-override`, { method: 'POST', body: { priority_level, reason } }),
  clearPriorityOverride: (id: string, reason: string) =>
    apiRequest<PriorityOverrideOut>(`/decision-agent/incidents/${id}/priority-override/clear`, { method: 'POST', body: { reason } }),
  emergencies: (params: { status?: ('OPEN' | 'ACKNOWLEDGED' | 'SUPERSEDED')[]; limit?: number }) =>
    apiRequest<EmergencyList>('/decision-agent/emergencies', { query: { status: params.status, limit: params.limit ?? 50 } }),
  acknowledgeEscalation: (id: string, note?: string) =>
    apiRequest<EscalationOut>(`/decision-agent/escalations/${id}/acknowledge`, { method: 'POST', body: { note: note || null } }),

  /** 404 when no cross-department analysis has been run for the incident. */
  coordination: (incidentId: string) =>
    apiRequest<CoordinationOut>(`/decision-agent/incidents/${incidentId}/cross-department-impacts`),
  runCoordination: (incidentId: string) =>
    apiRequest<CoordinationOut>(`/decision-agent/incidents/${incidentId}/cross-department-impacts`, { method: 'POST', timeoutMs: 90_000 }),
  coordinations: (params: { department?: DepartmentCode; limit?: number; offset?: number }) =>
    apiRequest<Listing<CoordinationSummary>>('/decision-agent/cross-department-impacts', { query: { ...params, latest_only: true } }),

  // ---------------------------------------------------------- action plans

  plans: (params: { status?: ActionPlanStatus[]; department?: DepartmentCode; incident_id?: string; planned_work_id?: string; priority_level?: PriorityLevel; limit?: number; offset?: number }) =>
    apiRequest<Listing<PlanSummary>>('/action-plans', { query: { ...params } }),
  plan: (id: string) => apiRequest<PlanOut>(`/action-plans/${id}`),
  planHistory: (id: string) => apiRequest<PlanHistory>(`/action-plans/${id}/history`),
  /** Administrator decisions on a plan awaiting approval. */
  approvePlan: (id: string, comments?: string) => apiRequest<PlanOut>(`/action-plans/${id}/approve`, { method: 'POST', body: { comments: comments || null } }),
  rejectPlan: (id: string, reason: string) => apiRequest<PlanOut>(`/action-plans/${id}/reject`, { method: 'POST', body: { reason } }),
  modifyPlan: (id: string, body: PlanModification) => apiRequest<PlanOut>(`/action-plans/${id}/modify`, { method: 'POST', body }),

  // ---------------------------------------------------------- field tasks
  tasks: (params: { status?: TaskStatus[]; action_plan_id?: string; limit?: number; offset?: number }) =>
    apiRequest<Listing<FieldTask>>('/tasks', { query: { ...params } }),
  createTask: (body: { action_plan_id: string; action_id: string; assigned_to: string }) =>
    apiRequest<FieldTask>('/tasks', { method: 'POST', body }),
  reassignTask: (id: string, assigned_to: string, reason: string) =>
    apiRequest<FieldTask>(`/tasks/${id}/assignee`, { method: 'PATCH', body: { assigned_to, reason } }),
  taskUpdates: (id: string) => apiRequest<TaskUpdate[]>(`/tasks/${id}/updates`),
  fieldWorkers: (department?: DepartmentCode) =>
    apiRequest<FieldWorker[]>('/users', { query: { role: 'FIELD_WORKER', department } }),
  // ---------------------------------------------------------- audit log (read-only)
  auditLogs: (params: AuditQuery) => apiRequest<Listing<AuditEntry>>('/audit-logs', { query: { ...params } }),
  auditFacets: () => apiRequest<AuditFacets>('/audit-logs/facets'),

  /** Runs (or reuses) the central agent's decision and stores a PENDING_APPROVAL plan. */
  generatePlan: (subject: { incident_id?: string; planned_work_id?: string }) =>
    apiRequest<PlanOut>('/action-plans/generate', { method: 'POST', body: subject, timeoutMs: 120_000 }),

  // ---------------------------------------------------------- planned-work conflicts

  conflicts: (params: { status?: ConflictStatus[]; department?: DepartmentCode; work_id?: string; limit?: number; offset?: number }) =>
    apiRequest<Listing<ConflictOut>>('/planned-work-conflicts', { query: { ...params } }),
  detectConflicts: (workId?: string) =>
    apiRequest<unknown>('/planned-work-conflicts/detect', { method: 'POST', body: workId ? { work_id: workId } : null, timeoutMs: 90_000 }),
  acknowledgeConflict: (id: string, note?: string) =>
    apiRequest<ConflictOut>(`/planned-work-conflicts/${id}/acknowledge`, { method: 'POST', body: { note: note || null } }),
  resolveConflict: (id: string, resolution: ConflictResolution, note: string) =>
    apiRequest<ConflictOut>(`/planned-work-conflicts/${id}/resolve`, { method: 'POST', body: { resolution, note } }),
  dismissConflict: (id: string, note: string) =>
    apiRequest<ConflictOut>(`/planned-work-conflicts/${id}/dismiss`, { method: 'POST', body: { note } }),
  reopenConflict: (id: string, note: string) =>
    apiRequest<ConflictOut>(`/planned-work-conflicts/${id}/reopen`, { method: 'POST', body: { note } }),

  // ---------------------------------------------------------- map markers (drawn on the City Blueprint)

  incidentMarkers: (params: { bbox?: string; limit?: number }) =>
    apiRequest<Listing<IncidentMarker>>('/gis/incidents', { query: { ...params, limit: params.limit ?? 2000 } }),
  /** Ongoing and scheduled planned work, with locations, for the map. */
  activePlannedWork: () =>
    apiRequest<Listing<UrbanEntity>>('/urban-state/entities', { query: { entity_type: ['PLANNED_WORK'], active_only: true, limit: 500 } }),
};
