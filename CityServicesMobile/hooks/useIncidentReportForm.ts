import { useCallback, useRef, useState } from 'react';

import { submitIncidentReport } from '@/services/incidentService';
import type { Department } from '@/types/department';
import type { ReportEvidence } from '@/types/evidence';
import type {
  DurationOption,
  IncidentField,
  IncidentFieldErrors,
  IncidentReportDraft,
  IncidentSubmission,
  ReportType,
  Severity,
} from '@/types/incident';
import { validateIncidentReport } from '@/utils/validation';

const emptyDraft: IncidentReportDraft = {
  reportType: null,
  department: null,
  categoryId: null,
  title: '',
  description: '',
  severity: null,
  expectedDuration: null,
};

export type SubmitOutcome =
  | { status: 'invalid'; errors: IncidentFieldErrors }
  | { status: 'failed' }
  | { status: 'submitted' }
  | { status: 'ignored' };

/** State and actions for the incident report form. UI-agnostic. */
export function useIncidentReportForm() {
  const [draft, setDraft] = useState<IncidentReportDraft>(emptyDraft);
  const [errors, setErrors] = useState<IncidentFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submission, setSubmission] = useState<IncidentSubmission | null>(null);
  // Blocks a fast double-tap before the `submitting` state has re-rendered.
  const inFlight = useRef(false);

  const clearErrors = useCallback((...fields: IncidentField[]) => {
    setFormError(null);
    setErrors((current) => {
      if (!fields.some((field) => current[field])) return current;
      const next = { ...current };
      fields.forEach((field) => delete next[field]);
      return next;
    });
  }, []);

  const setReportType = (reportType: ReportType) => {
    setDraft((current) => ({
      ...current,
      reportType,
      // Planned work has no "Critical" option; drop it rather than keep an invalid value.
      severity:
        reportType === 'planned' && current.severity === 'critical' ? null : current.severity,
    }));
    clearErrors('reportType', 'severity');
  };

  const setDepartment = (department: Department) => {
    setDraft((current) =>
      current.department === department ? current : { ...current, department, categoryId: null },
    );
    clearErrors('department', 'category');
  };

  const setCategory = (categoryId: string) => {
    setDraft((current) => ({ ...current, categoryId }));
    clearErrors('category');
  };

  const setTitle = (title: string) => {
    setDraft((current) => ({ ...current, title }));
    clearErrors('title');
  };

  const setDescription = (description: string) => {
    setDraft((current) => ({ ...current, description }));
    clearErrors('description');
  };

  const setSeverity = (severity: Severity) => {
    setDraft((current) => ({ ...current, severity }));
    clearErrors('severity');
  };

  /** Selecting the current duration again clears it, since the field is optional. */
  const toggleExpectedDuration = (expectedDuration: DurationOption) => {
    setDraft((current) => ({
      ...current,
      expectedDuration: current.expectedDuration === expectedDuration ? null : expectedDuration,
    }));
  };

  const reset = () => {
    setDraft(emptyDraft);
    setErrors({});
    setFormError(null);
  };

  const startNewReport = () => {
    reset();
    setSubmission(null);
  };

  /** Validate the details step only. Shows field errors and returns them. */
  const validateDetails = (): IncidentFieldErrors => {
    const validation = validateIncidentReport(draft);
    const nextErrors = validation.ok ? {} : validation.errors;
    setErrors(nextErrors);
    setFormError(null);
    return nextErrors;
  };

  const submit = async (evidence: ReportEvidence, workerId: string): Promise<SubmitOutcome> => {
    if (inFlight.current) return { status: 'ignored' };

    const validation = validateIncidentReport(draft);
    if (!validation.ok) {
      setErrors(validation.errors);
      return { status: 'invalid', errors: validation.errors };
    }

    inFlight.current = true;
    setSubmitting(true);
    setFormError(null);
    try {
      const result = await submitIncidentReport(validation.report, evidence, workerId);
      if (!result.ok) {
        setFormError(result.message);
        return { status: 'failed' };
      }
      reset();
      setSubmission(result.submission);
      return { status: 'submitted' };
    } catch {
      setFormError('The report could not be submitted. Check your connection and try again.');
      return { status: 'failed' };
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  const isDirty =
    draft.reportType !== null ||
    draft.department !== null ||
    draft.categoryId !== null ||
    draft.title.length > 0 ||
    draft.description.length > 0 ||
    draft.severity !== null ||
    draft.expectedDuration !== null;

  return {
    draft,
    errors,
    formError,
    submitting,
    submission,
    isDirty,
    setReportType,
    setDepartment,
    setCategory,
    setTitle,
    setDescription,
    setSeverity,
    toggleExpectedDuration,
    reset,
    startNewReport,
    validateDetails,
    submit,
  };
}
