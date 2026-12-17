/**
 * The app's single gateway to backend data. Screens use these methods through
 * the TanStack Query hooks in hooks/queries.ts and never import mock data.
 *
 * Today this is backed by an on-device mock (services/mock/mockApi.ts).
 * Future implementations: Firebase Auth/Firestore/Storage for identity, records
 * and photos; the FastAPI + LangGraph Urban ATC backend for analysis and plans.
 */
import type { ImpactAnalysis } from '@/types/analysis';
import type { LoginCredentials, LoginResult } from '@/types/auth';
import type { DashboardSummary } from '@/types/dashboard';
import type { ReportEvidence } from '@/types/evidence';
import type { HistoryEvent } from '@/types/history';
import type { AppNotification } from '@/types/notifications';
import type { TechnicianPlanView } from '@/types/plans';
import type { IncidentInput, PlannedWorkInput, Submission } from '@/types/reports';
import type { Task, TaskUpdateInput } from '@/types/tasks';
import type { Technician } from '@/types/technician';
import type { VerificationRequest, VerificationResponseInput } from '@/types/verification';

import { mockApi } from './mock/mockApi';

export { ApiError, type ApiErrorCode } from './apiError';

export interface UrbanAtcApi {
  auth: {
    signIn(credentials: LoginCredentials): Promise<LoginResult>;
  };
  dashboard: {
    getSummary(technician: Technician): Promise<DashboardSummary>;
  };
  tasks: {
    list(technician: Technician): Promise<Task[]>;
    get(technician: Technician, taskId: string): Promise<Task>;
    start(technician: Technician, taskId: string): Promise<Task>;
    addUpdate(technician: Technician, taskId: string, input: TaskUpdateInput): Promise<Task>;
  };
  verification: {
    list(technician: Technician): Promise<VerificationRequest[]>;
    get(technician: Technician, requestId: string): Promise<VerificationRequest>;
    respond(
      technician: Technician,
      requestId: string,
      input: VerificationResponseInput,
    ): Promise<VerificationRequest>;
  };
  plans: {
    list(technician: Technician): Promise<TechnicianPlanView[]>;
    get(technician: Technician, planId: string): Promise<TechnicianPlanView>;
    acknowledge(technician: Technician, planId: string): Promise<TechnicianPlanView>;
  };
  analysis: {
    get(technician: Technician, analysisId: string): Promise<ImpactAnalysis>;
  };
  notifications: {
    list(technician: Technician): Promise<AppNotification[]>;
    markRead(technician: Technician, notificationId: string): Promise<void>;
    markAllRead(technician: Technician): Promise<void>;
  };
  history: {
    list(technician: Technician): Promise<HistoryEvent[]>;
  };
  reports: {
    list(technician: Technician): Promise<Submission[]>;
    submitPlannedWork(
      technician: Technician,
      input: PlannedWorkInput,
      evidence: ReportEvidence | null,
    ): Promise<Submission>;
    submitIncident(
      technician: Technician,
      input: IncidentInput,
      evidence: ReportEvidence,
    ): Promise<Submission>;
  };
  demo: {
    reset(): Promise<void>;
  };
}

export const api: UrbanAtcApi = mockApi;
