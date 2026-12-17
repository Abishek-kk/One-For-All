import type { Department } from './department';
import type { Severity } from './reports';
import type { SiteLocation } from './tasks';

/** pending = unverified; verified = confirmed; different = observed otherwise. */
export type VerificationStatus = 'pending' | 'verified' | 'different' | 'unavailable';

export type VerificationOutcome = 'confirmed' | 'different' | 'unavailable';

export interface VerificationResponse {
  outcome: VerificationOutcome;
  /** What the technician actually observed, for `different`. */
  observation: string | null;
  description: string;
  photoUris: string[];
  respondedBy: string;
  /** ISO 8601. */
  respondedAt: string;
}

export interface VerificationRequest {
  id: string;
  department: Department;
  location: SiteLocation;
  /** The question, e.g. "Position and condition of valve V-115". */
  infoToVerify: string;
  /** What the records currently say. */
  recordedValue: string;
  reason: string;
  priority: Exclude<Severity, 'critical'>;
  /** ISO 8601. */
  requestedAt: string;
  requestedBy: string;
  relatedPlanId: string | null;
  status: VerificationStatus;
  response: VerificationResponse | null;
}

export interface VerificationResponseInput {
  outcome: VerificationOutcome;
  observation: string | null;
  description: string;
  photoUris: string[];
}
