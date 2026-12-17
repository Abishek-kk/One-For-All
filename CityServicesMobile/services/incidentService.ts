import type { EvidenceRecord, ReportEvidence } from '@/types/evidence';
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
 * TEMPORARY: photos are not uploaded yet, so their "URLs" are the local file URIs.
 * Replace with a real upload that returns the stored image URLs.
 */
async function uploadPhotos(evidence: ReportEvidence): Promise<string[]> {
  return evidence.photos.map((photo) => photo.uri);
}

/**
 * TEMPORARY mock submission. Nothing is stored. Replace the body with the real
 * API call; callers depend only on the `SubmitIncidentResult` contract.
 */
export async function submitIncidentReport(
  report: IncidentReport,
  evidence: ReportEvidence,
  workerId: string,
): Promise<SubmitIncidentResult> {
  await new Promise((resolve) => setTimeout(resolve, MOCK_LATENCY_MS));

  const reportId = generateMockReportId(report);
  const imageUrls = await uploadPhotos(evidence);
  const record: EvidenceRecord = {
    reportId,
    department: report.department,
    workerId,
    imageUrls,
    latitude: evidence.location.latitude,
    longitude: evidence.location.longitude,
    address: evidence.location.address,
    capturedAt: evidence.location.capturedAt,
    photos: evidence.photos.map((photo, index) => ({
      url: imageUrls[index] ?? photo.uri,
      capturedAt: photo.capturedAt,
    })),
  };

  return { ok: true, submission: { reportId, report, evidence: record } };
}
