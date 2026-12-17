/**
 * TanStack Query hooks for every backend resource. Screens use these instead
 * of calling the API directly, so caching, loading and error states are uniform.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from '@/services/api';
import type { ReportEvidence } from '@/types/evidence';
import type { IncidentInput, PlannedWorkInput } from '@/types/reports';
import type { TaskUpdateInput } from '@/types/tasks';
import type { VerificationResponseInput } from '@/types/verification';

import { useTechnician } from './useTechnician';

const scope = (employeeId: string) => ['urban-atc', employeeId] as const;

export const queryKeys = {
  all: scope,
  dashboard: (id: string) => [...scope(id), 'dashboard'] as const,
  tasks: (id: string) => [...scope(id), 'tasks'] as const,
  task: (id: string, taskId: string) => [...scope(id), 'tasks', taskId] as const,
  verifications: (id: string) => [...scope(id), 'verifications'] as const,
  verification: (id: string, requestId: string) =>
    [...scope(id), 'verifications', requestId] as const,
  plans: (id: string) => [...scope(id), 'plans'] as const,
  plan: (id: string, planId: string) => [...scope(id), 'plans', planId] as const,
  incidentAnalysis: (id: string, incidentId: string) =>
    [...scope(id), 'intelligence', 'incident', incidentId] as const,
  recentAnalyses: (id: string) => [...scope(id), 'intelligence', 'recent'] as const,
  notifications: (id: string) => [...scope(id), 'notifications'] as const,
  history: (id: string) => [...scope(id), 'history'] as const,
  submissions: (id: string) => [...scope(id), 'submissions'] as const,
};

/** Any change can move dashboard counts, badges and history, so refresh the technician's data. */
function useInvalidateAll() {
  const queryClient = useQueryClient();
  const technician = useTechnician();
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.all(technician.employeeId) });
}

// ------------------------------------------------------------- Queries

export function useDashboardSummary() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.dashboard(technician.employeeId),
    queryFn: () => api.dashboard.getSummary(technician),
  });
}

export function useTasks() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.tasks(technician.employeeId),
    queryFn: () => api.tasks.list(technician),
  });
}

export function useTask(taskId: string) {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.task(technician.employeeId, taskId),
    queryFn: () => api.tasks.get(technician, taskId),
  });
}

export function useVerifications() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.verifications(technician.employeeId),
    queryFn: () => api.verification.list(technician),
  });
}

export function useVerification(requestId: string) {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.verification(technician.employeeId, requestId),
    queryFn: () => api.verification.get(technician, requestId),
  });
}

export function usePlans() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.plans(technician.employeeId),
    queryFn: () => api.plans.list(technician),
  });
}

export function usePlan(planId: string) {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.plan(technician.employeeId, planId),
    queryFn: () => api.plans.get(technician, planId),
  });
}

const DEFAULT_POLL_SECONDS = 5;
const RECENT_POLL_MS = 10_000;

/** An incident and its AI analysis from the Urban ATC server. Polls while the automatic
 * analysis of a new report is still running. */
export function useIncidentAnalysis(incidentId: string) {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.incidentAnalysis(technician.employeeId, incidentId),
    queryFn: () => api.intelligence.getIncidentAnalysis(incidentId),
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.state === 'PENDING'
        ? (data.poll_after_seconds ?? DEFAULT_POLL_SECONDS) * 1000
        : false;
    },
  });
}

/** Recently analysed incidents for the dashboard; polls while any analysis is running. */
export function useRecentAnalyses(limit = 5) {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.recentAnalyses(technician.employeeId),
    queryFn: () => api.intelligence.listRecent(limit),
    refetchInterval: (query) =>
      query.state.data?.some((item) => item.state === 'PENDING') ? RECENT_POLL_MS : false,
  });
}

export function useNotifications() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.notifications(technician.employeeId),
    queryFn: () => api.notifications.list(technician),
  });
}

export function useUnreadNotificationCount(): number {
  const { data } = useNotifications();
  return data?.filter((notification) => !notification.read).length ?? 0;
}

export function useHistory() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.history(technician.employeeId),
    queryFn: () => api.history.list(technician),
  });
}

export function useSubmissions() {
  const technician = useTechnician();
  return useQuery({
    queryKey: queryKeys.submissions(technician.employeeId),
    queryFn: () => api.reports.list(technician),
  });
}

// ----------------------------------------------------------- Mutations

export function useStartTask() {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (taskId: string) => api.tasks.start(technician, taskId),
    onSuccess: invalidate,
  });
}

export function useAddTaskUpdate(taskId: string) {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (input: TaskUpdateInput) => api.tasks.addUpdate(technician, taskId, input),
    onSuccess: invalidate,
  });
}

export function useRespondToVerification(requestId: string) {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (input: VerificationResponseInput) =>
      api.verification.respond(technician, requestId, input),
    onSuccess: invalidate,
  });
}

export function useAcknowledgePlan(planId: string) {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: () => api.plans.acknowledge(technician, planId),
    onSuccess: invalidate,
  });
}

export function useMarkNotificationRead() {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (notificationId: string) => api.notifications.markRead(technician, notificationId),
    onSuccess: invalidate,
  });
}

export function useMarkAllNotificationsRead() {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: () => api.notifications.markAllRead(technician),
    onSuccess: invalidate,
  });
}

export function useSubmitPlannedWork() {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({
      input,
      evidence,
    }: {
      input: PlannedWorkInput;
      evidence: ReportEvidence | null;
    }) => api.reports.submitPlannedWork(technician, input, evidence),
    onSuccess: invalidate,
  });
}

export function useSubmitIncident() {
  const technician = useTechnician();
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ input, evidence }: { input: IncidentInput; evidence: ReportEvidence }) =>
      api.reports.submitIncident(technician, input, evidence),
    onSuccess: invalidate,
  });
}

/** Run a new analysis of an incident (department and central administrators). */
export function useRequestAnalysis(incidentId: string) {
  const technician = useTechnician();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.intelligence.requestAnalysis(incidentId),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({
          queryKey: queryKeys.incidentAnalysis(technician.employeeId, incidentId),
        }),
        queryClient.invalidateQueries({
          queryKey: queryKeys.recentAnalyses(technician.employeeId),
        }),
      ]),
  });
}

export function useResetDemoData() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: () => api.demo.reset(), onSuccess: invalidate });
}
