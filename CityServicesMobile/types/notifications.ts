import type { AppLink } from './dashboard';

export type NotificationType =
  | 'task_assigned'
  | 'plan_approved'
  | 'report_rejected'
  | 'instructions_modified'
  | 'verification_request'
  | 'schedule_changed'
  | 'replanning_alert';

export interface AppNotification {
  id: string;
  recipientId: string;
  type: NotificationType;
  title: string;
  body: string;
  /** Longer explanation shown on the detail screen. */
  detail: string;
  /** ISO 8601. */
  createdAt: string;
  read: boolean;
  link: AppLink | null;
}
