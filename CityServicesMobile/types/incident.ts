import type { Department } from './department';
import type { EvidenceRecord } from './evidence';

export type ReportType = 'planned' | 'incident';

export type Severity = 'critical' | 'high' | 'medium' | 'low';

export type DurationOption = 'under_1h' | '1_4h' | '4_8h' | 'about_1d' | 'multi_day';

export interface IncidentCategory {
  id: string;
  label: string;
}

/** Form state: selections start empty until the technician makes them. */
export interface IncidentReportDraft {
  reportType: ReportType | null;
  department: Department | null;
  categoryId: string | null;
  title: string;
  description: string;
  severity: Severity | null;
  expectedDuration: DurationOption | null;
}

/** A draft that has passed validation. */
export interface IncidentReport {
  reportType: ReportType;
  department: Department;
  categoryId: string;
  title: string;
  description: string;
  severity: Severity;
  expectedDuration: DurationOption | null;
}

export type IncidentField =
  'reportType' | 'department' | 'category' | 'title' | 'description' | 'severity';

export type IncidentFieldErrors = Partial<Record<IncidentField, string>>;

export interface IncidentSubmission {
  reportId: string;
  report: IncidentReport;
  /** Photos and GPS location associated with this report. */
  evidence: EvidenceRecord;
}

export type SubmitIncidentResult =
  { ok: true; submission: IncidentSubmission } | { ok: false; message: string };
