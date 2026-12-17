import type { Department } from './department';
import type { EvidenceRecord } from './evidence';

export type ReportType = 'planned' | 'incident';

export type Severity = 'critical' | 'high' | 'medium' | 'low';

export type DurationOption = 'under_1h' | '1_4h' | '4_8h' | 'about_1d' | 'multi_day';

export type IncidentSituation = 'escalating' | 'ongoing' | 'contained' | 'resolved';

export type CoordinationRequirement =
  | 'road_closure'
  | 'traffic_diversion'
  | 'power_shutdown'
  | 'water_interruption'
  | 'waste_collection_change'
  | 'heavy_machinery';

export interface ReportCategory {
  id: string;
  label: string;
}

export interface PlannedWorkInput {
  department: Department;
  categoryId: string;
  title: string;
  description: string;
  /** ISO 8601. */
  plannedStart: string;
  expectedDuration: DurationOption;
  locationDescription: string;
  requirements: CoordinationRequirement[];
  additionalNotes: string;
}

export interface IncidentInput {
  department: Department;
  categoryId: string;
  title: string;
  description: string;
  severity: Severity;
  situation: IncidentSituation;
}

export type SubmissionStatus = 'submitted' | 'under_review' | 'returned' | 'accepted';

interface SubmissionBase {
  /** Report ID, e.g. INC-261217-4821. */
  id: string;
  technicianId: string;
  department: Department;
  categoryId: string;
  title: string;
  description: string;
  /** ISO 8601. */
  submittedAt: string;
  status: SubmissionStatus;
  /** Photos and GPS association; null when no GPS fix was attached. */
  evidence: EvidenceRecord | null;
  statusNote: string | null;
}

export interface PlannedWorkSubmission extends SubmissionBase {
  type: 'planned';
  plannedStart: string;
  expectedDuration: DurationOption;
  locationDescription: string;
  requirements: CoordinationRequirement[];
  additionalNotes: string;
  photoCount: number;
}

export interface IncidentSubmission extends SubmissionBase {
  type: 'incident';
  severity: Severity;
  situation: IncidentSituation;
  photoCount: number;
  /** The incident's ID on the Urban ATC server; absent for demo-only reports. */
  serverIncidentId?: string | null;
}

export type Submission = PlannedWorkSubmission | IncidentSubmission;
