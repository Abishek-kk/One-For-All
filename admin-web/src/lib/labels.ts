/** Labels and badge tones for the AI agent's enums. Every badge also shows its text. */
import type {
  ActionPlanStatus,
  ActionPriority,
  ConfidenceLevel,
  ConflictStatus,
  DataReliability,
  DepartmentRelevance,
  FindingClass,
  ImpactStatus,
  ReliabilityStatus,
  RiskLevel,
} from '@/api/aiTypes';
import type { DepartmentCode } from '@/api/types';

import { departmentName } from './departments';
import { humanize } from './format';
import type { Tone } from './status';

export const RISK_TONE: Record<RiskLevel, Tone> = { CRITICAL: 'danger', HIGH: 'warning', MEDIUM: 'info', LOW: 'neutral' };

export const CONFIDENCE_LABEL: Record<ConfidenceLevel, string> = {
  HIGH: 'High confidence',
  MEDIUM: 'Medium confidence',
  LOW: 'Low confidence',
  INSUFFICIENT_DATA: 'Insufficient data',
};
export const CONFIDENCE_TONE: Record<ConfidenceLevel, Tone> = { HIGH: 'success', MEDIUM: 'info', LOW: 'warning', INSUFFICIENT_DATA: 'danger' };

/** How well an impact is supported. Only CONFIRMED says it happened. */
export const IMPACT_STATUS_LABEL: Record<ImpactStatus, string> = {
  CONFIRMED: 'Confirmed',
  POTENTIAL: 'Potential',
  UNVERIFIED: 'Unverified',
  UNKNOWN: 'Unknown',
};
export const IMPACT_STATUS_TONE: Record<ImpactStatus, Tone> = { CONFIRMED: 'danger', POTENTIAL: 'warning', UNVERIFIED: 'neutral', UNKNOWN: 'muted' };

export const RELIABILITY_LABEL: Record<ReliabilityStatus, string> = {
  VERIFIED: 'Verified',
  UNVERIFIED: 'Unverified',
  SIMULATED: 'Simulated',
  OUTDATED: 'Outdated',
  UNKNOWN: 'Reliability unknown',
};
export const RELIABILITY_TONE: Record<ReliabilityStatus, Tone> = { VERIFIED: 'success', UNVERIFIED: 'warning', SIMULATED: 'danger', OUTDATED: 'warning', UNKNOWN: 'muted' };

export const OVERALL_RELIABILITY: Record<DataReliability['overall'], [string, Tone]> = {
  VERIFIED_DATA: ['Verified data', 'success'],
  MIXED: ['Mixed verified and unverified data', 'warning'],
  UNVERIFIED_DATA: ['Unverified data', 'warning'],
  SIMULATED_DATA: ['Simulated data', 'danger'],
  INSUFFICIENT_DATA: ['Insufficient data', 'danger'],
};

/** Cross-department finding classes. Only VERIFIED_DEPENDENCY says two assets are connected. */
export const FINDING_CLASS: Record<FindingClass, { label: string; tone: Tone; meaning: string }> = {
  VERIFIED_DEPENDENCY: {
    label: 'Confirmed dependency',
    tone: 'danger',
    meaning: 'A declared, evidenced dependency between real assets.',
  },
  POSSIBLE_IMPACT: {
    label: 'Potential impact',
    tone: 'warning',
    meaning: 'A rule or unverified dependency suggests an effect; not confirmed.',
  },
  SPATIAL_PROXIMITY: {
    label: 'Nearby only',
    tone: 'info',
    meaning: 'Measured distance only. Being near is never treated as a connection.',
  },
  UNKNOWN: { label: 'Unknown', tone: 'muted', meaning: 'Could not be determined from the available data.' },
};

export const RELEVANCE_LABEL: Record<DepartmentRelevance, string> = {
  PRIMARY: 'Primary department',
  LINKED_BY_DEPENDENCY: 'Linked by confirmed dependency',
  POTENTIALLY_AFFECTED: 'Potentially affected',
  NEARBY_ONLY: 'Nearby infrastructure only',
  UNDETERMINED: 'Undetermined',
  NOT_INDICATED: 'Not indicated',
};

export const PLAN_STATUS_LABEL: Record<ActionPlanStatus, string> = {
  PENDING_APPROVAL: 'Awaiting approval',
  APPROVED: 'Approved',
  REJECTED: 'Rejected',
  MODIFICATION_REQUESTED: 'Changes requested',
  UNDER_EXECUTION: 'Under execution',
  COMPLETED: 'Completed',
  SUPERSEDED: 'Superseded',
  CANCELLED: 'Cancelled',
};
export const PLAN_STATUS_TONE: Record<ActionPlanStatus, Tone> = {
  PENDING_APPROVAL: 'warning',
  APPROVED: 'success',
  REJECTED: 'danger',
  MODIFICATION_REQUESTED: 'warning',
  UNDER_EXECUTION: 'progress',
  COMPLETED: 'success',
  SUPERSEDED: 'muted',
  CANCELLED: 'muted',
};

export const ACTION_PRIORITY_TONE: Record<ActionPriority, Tone> = { IMMEDIATE: 'danger', HIGH: 'warning', MEDIUM: 'info', LOW: 'neutral' };

export const CONFLICT_STATUS_TONE: Record<ConflictStatus, Tone> = {
  OPEN: 'warning',
  ACKNOWLEDGED: 'info',
  RESOLVED: 'success',
  DISMISSED: 'muted',
  CLEARED: 'muted',
};

/** "WATER" -> "Water Management"; "CENTRAL_COORDINATION" -> "Central coordination". */
export function actionDepartmentName(code: string): string {
  return ['WATER', 'ROADS_TRAFFIC', 'ELECTRICITY', 'WASTE_MANAGEMENT'].includes(code) ? departmentName(code as DepartmentCode) : humanize(code);
}

/** Who did something. The server has no endpoint to look up another user's name. */
export function actorLabel(userId: string | null | undefined, myId: string): string {
  if (!userId) return 'System';
  if (userId === myId) return 'You';
  return `User ${userId.slice(0, 8)}`;
}
