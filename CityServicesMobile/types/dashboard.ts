import type { Department } from './department';
import type { HistoryEvent } from './history';
import type { VerificationRequest } from './verification';

export type { Department };

/** Shared lifecycle used by tasks and the dashboard summary. */
export type WorkStatus = 'pending' | 'approved' | 'in_progress' | 'completed';

export type WorkSummaryCounts = Record<WorkStatus, number>;

export type AlertLevel = 'critical' | 'warning' | 'info';

export interface UrbanAlert {
  id: string;
  level: AlertLevel;
  title: string;
  body: string;
  /** ISO 8601. */
  issuedAt: string;
  link: AppLink | null;
}

export type AppLink =
  | { kind: 'task'; id: string }
  | { kind: 'plan'; id: string }
  | { kind: 'verification'; id: string }
  | { kind: 'analysis'; id: string }
  | { kind: 'history' };

export interface DashboardSummary {
  counts: WorkSummaryCounts;
  alerts: UrbanAlert[];
  pendingVerifications: VerificationRequest[];
  pendingVerificationCount: number;
  recentActivity: HistoryEvent[];
  unreadNotifications: number;
}
