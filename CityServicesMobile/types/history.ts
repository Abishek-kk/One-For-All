import type { AppLink } from './dashboard';

export type HistoryKind =
  | 'report_submitted'
  | 'task_started'
  | 'progress_updated'
  | 'obstacle_reported'
  | 'assistance_requested'
  | 'task_completed'
  | 'verification_submitted'
  | 'plan_decision'
  | 'plan_acknowledged';

export type HistoryCategory = 'reports' | 'tasks' | 'verifications' | 'plans';

export interface HistoryEvent {
  id: string;
  technicianId: string;
  kind: HistoryKind;
  title: string;
  description: string;
  /** ISO 8601. */
  at: string;
  link: AppLink | null;
}
