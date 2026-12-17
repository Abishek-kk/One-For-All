import type { IncidentReport, SubmitIncidentResult } from '@/types/incident';

const MOCK_LATENCY_MS = 1500;

const pad = (value: number) => String(value).padStart(2, '0');

/** Temporary, human-readable ID such as INC-261217-4821. Not guaranteed unique. */
function generateMockReportId({ reportType }: IncidentReport, now = new Date()): string {
  const prefix = reportType === 'planned' ? 'PLN' : 'INC';
  const date = `${String(now.getFullYear()).slice(-2)}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
  const suffix = Math.floor(1000 + Math.random() * 9000);
  return `${prefix}-${date}-${suffix}`;
}

/**
 * TEMPORARY mock submission. Nothing is stored. Replace the body with the real
 * API call; callers depend only on the `SubmitIncidentResult` contract.
 */
export async function submitIncidentReport(report: IncidentReport): Promise<SubmitIncidentResult> {
  await new Promise((resolve) => setTimeout(resolve, MOCK_LATENCY_MS));
  return { ok: true, submission: { reportId: generateMockReportId(report), report } };
}
