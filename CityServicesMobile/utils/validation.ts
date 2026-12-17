import { severityScale } from '@/constants/incidentOptions';
import type { LoginFieldErrors } from '@/types/auth';
import type { IncidentFieldErrors, IncidentReport, IncidentReportDraft } from '@/types/incident';

export function validateLoginForm(employeeId: string, password: string): LoginFieldErrors {
  const errors: LoginFieldErrors = {};

  if (employeeId.trim().length === 0) {
    errors.employeeId = 'Enter your Employee ID.';
  }
  if (password.length === 0) {
    errors.password = 'Enter your password.';
  }

  return errors;
}

export type IncidentValidationResult =
  { ok: true; report: IncidentReport } | { ok: false; errors: IncidentFieldErrors };

export function validateIncidentReport(draft: IncidentReportDraft): IncidentValidationResult {
  const errors: IncidentFieldErrors = {};
  const title = draft.title.trim();
  const description = draft.description.trim();

  if (!draft.reportType) errors.reportType = 'Select a report type.';
  if (!draft.department) errors.department = 'Select a department.';
  if (!draft.categoryId) {
    errors.category = draft.department ? 'Select a category.' : 'Select a department first.';
  }
  if (title.length === 0) errors.title = 'Enter a short title.';
  if (description.length === 0) errors.description = 'Describe the work or issue.';

  if (!draft.severity) {
    errors.severity =
      draft.reportType === 'planned' ? 'Select an operational priority.' : 'Select a severity.';
  } else if (
    draft.reportType &&
    !severityScale[draft.reportType].options.includes(draft.severity)
  ) {
    errors.severity = 'Select an operational priority suitable for planned work.';
  }

  const { reportType, department, categoryId, severity } = draft;
  if (hasErrors(errors) || !reportType || !department || !categoryId || !severity) {
    return { ok: false, errors };
  }

  return {
    ok: true,
    report: {
      reportType,
      department,
      categoryId,
      title,
      description,
      severity,
      expectedDuration: draft.expectedDuration,
    },
  };
}

export const hasErrors = (errors: object): boolean => Object.keys(errors).length > 0;

export type EvidenceField = 'photos' | 'location';
export type EvidenceFieldErrors = Partial<Record<EvidenceField, string>>;

interface EvidenceInput {
  reportType: IncidentReportDraft['reportType'];
  photoCount: number;
  hasLocation: boolean;
  locationVerified: boolean;
}

/** Unexpected incidents need photo evidence; planned work may omit photos. Both need a verified location. */
export function validateEvidence({
  reportType,
  photoCount,
  hasLocation,
  locationVerified,
}: EvidenceInput): EvidenceFieldErrors {
  const errors: EvidenceFieldErrors = {};

  if (reportType === 'incident' && photoCount === 0) {
    errors.photos = 'Add at least one photo of the incident.';
  }
  if (!hasLocation) {
    errors.location = 'Capture your current location.';
  } else if (!locationVerified) {
    errors.location = 'Confirm that the location on the map is correct.';
  }

  return errors;
}
