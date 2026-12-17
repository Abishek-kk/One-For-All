import type { IncidentStatus, PlannedWorkStatus, PriorityLevel, Severity } from '@/api/types';

/** Badge tones. Every badge also shows its text, so meaning never rests on colour alone. */
export type Tone = 'neutral' | 'info' | 'progress' | 'success' | 'warning' | 'danger' | 'muted';

export const STATUS_LABEL: Record<IncidentStatus | PlannedWorkStatus, string> = {
  REPORTED: 'Reported',
  UNDER_REVIEW: 'Under review',
  VERIFIED: 'Verified',
  ANALYZING: 'Analysing',
  PLAN_PENDING: 'Plan pending',
  APPROVED: 'Approved',
  IN_PROGRESS: 'In progress',
  RESOLVED: 'Resolved',
  REJECTED: 'Rejected',
  CLOSED: 'Closed',
  PENDING: 'Pending',
  MODIFICATION_REQUESTED: 'Changes requested',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
};

export const STATUS_TONE: Record<IncidentStatus | PlannedWorkStatus, Tone> = {
  REPORTED: 'warning',
  UNDER_REVIEW: 'warning',
  PENDING: 'warning',
  MODIFICATION_REQUESTED: 'warning',
  VERIFIED: 'info',
  ANALYZING: 'info',
  PLAN_PENDING: 'info',
  APPROVED: 'info',
  IN_PROGRESS: 'progress',
  RESOLVED: 'success',
  COMPLETED: 'success',
  CLOSED: 'muted',
  CANCELLED: 'muted',
  REJECTED: 'danger',
};

export const SEVERITY_TONE: Record<Severity | PriorityLevel, Tone> = {
  CRITICAL: 'danger',
  HIGH: 'warning',
  MEDIUM: 'info',
  LOW: 'neutral',
};

export const SEVERITY_LABEL: Record<Severity | PriorityLevel, string> = {
  CRITICAL: 'Critical',
  HIGH: 'High',
  MEDIUM: 'Medium',
  LOW: 'Low',
};

/** Incident lifecycle stages, as the backend groups them (IncidentLifecycle). */
export const INCIDENT_STAGES: { key: string; label: string; statuses: IncidentStatus[] }[] = [
  { key: 'pending', label: 'Awaiting review', statuses: ['REPORTED', 'UNDER_REVIEW'] },
  { key: 'active', label: 'Being handled', statuses: ['VERIFIED', 'ANALYZING', 'PLAN_PENDING', 'APPROVED', 'IN_PROGRESS'] },
  { key: 'closed', label: 'Closed', statuses: ['RESOLVED', 'REJECTED', 'CLOSED'] },
];

export const WORK_STAGES: { key: string; label: string; statuses: PlannedWorkStatus[] }[] = [
  { key: 'pending', label: 'Awaiting review', statuses: ['PENDING', 'UNDER_REVIEW', 'MODIFICATION_REQUESTED'] },
  { key: 'active', label: 'Being handled', statuses: ['APPROVED', 'IN_PROGRESS'] },
  { key: 'closed', label: 'Closed', statuses: ['COMPLETED', 'REJECTED', 'CANCELLED'] },
];
