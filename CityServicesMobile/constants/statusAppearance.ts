import type { ColorToken } from '@/constants/colors';
import type { InformationState } from '@/types/analysis';
import type { AlertLevel } from '@/types/dashboard';
import type { PlanStatus } from '@/types/plans';
import type { SubmissionStatus } from '@/types/reports';
import type { VerificationStatus } from '@/types/verification';

export interface Appearance {
  label: string;
  color: ColorToken;
  subtleColor: ColorToken;
}

export const planStatusAppearance: Record<PlanStatus, Appearance> = {
  awaiting_approval: { label: 'Awaiting Approval', color: 'warning', subtleColor: 'warningSubtle' },
  approved: { label: 'Approved', color: 'primary', subtleColor: 'primarySubtle' },
  rejected: { label: 'Rejected', color: 'error', subtleColor: 'errorSubtle' },
  modified: { label: 'Modified', color: 'warning', subtleColor: 'warningSubtle' },
  under_execution: { label: 'Under Execution', color: 'secondary', subtleColor: 'secondarySubtle' },
  completed: { label: 'Completed', color: 'success', subtleColor: 'successSubtle' },
};

export const verificationStatusAppearance: Record<VerificationStatus, Appearance> = {
  pending: { label: 'Unverified', color: 'warning', subtleColor: 'warningSubtle' },
  verified: { label: 'Verified', color: 'success', subtleColor: 'successSubtle' },
  different: { label: 'Verified · Different', color: 'primary', subtleColor: 'primarySubtle' },
  unavailable: { label: 'Unavailable', color: 'textSecondary', subtleColor: 'surfaceMuted' },
};

export const informationStateAppearance: Record<InformationState, Appearance> = {
  verified: { label: 'Verified', color: 'success', subtleColor: 'successSubtle' },
  unverified: { label: 'Unverified', color: 'warning', subtleColor: 'warningSubtle' },
  unavailable: { label: 'Unavailable', color: 'textSecondary', subtleColor: 'surfaceMuted' },
};

export const submissionStatusAppearance: Record<SubmissionStatus, Appearance> = {
  submitted: { label: 'Submitted', color: 'primary', subtleColor: 'primarySubtle' },
  under_review: { label: 'Under Review', color: 'warning', subtleColor: 'warningSubtle' },
  returned: { label: 'Returned', color: 'error', subtleColor: 'errorSubtle' },
  accepted: { label: 'Accepted', color: 'success', subtleColor: 'successSubtle' },
};

export const alertLevelAppearance: Record<AlertLevel, Appearance> = {
  critical: { label: 'Critical', color: 'error', subtleColor: 'errorSubtle' },
  warning: { label: 'Warning', color: 'warning', subtleColor: 'warningSubtle' },
  info: { label: 'Info', color: 'primary', subtleColor: 'primarySubtle' },
};
