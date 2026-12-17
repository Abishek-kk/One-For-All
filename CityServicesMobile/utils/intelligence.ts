import { isServerConfigured } from '@/services/server/config';
import type { CascadeImpact, IncidentAnalysis } from '@/types/intelligence';
import type { Submission } from '@/types/reports';

/** Every impact of an analysis, direct ones first, in the server's order. */
export function allImpacts(analysis: IncidentAnalysis): CascadeImpact[] {
  return [
    ...analysis.confirmed_impacts,
    ...analysis.potential_impacts,
    ...analysis.unverified_impacts,
    ...analysis.unknown_impacts,
  ].sort((a, b) => a.order - b.order || a.impact_id.localeCompare(b.impact_id));
}

export const impactSourceText: Record<CascadeImpact['source'], string> = {
  GIS: 'Mapped near the incident',
  DEPENDENCY_CONFIG: 'Declared infrastructure dependency',
  RULE: 'Cross-department rule',
};

export function formatDistance(meters: number | null): string | null {
  if (meters === null) return null;
  return meters < 1000 ? `${Math.round(meters)} m away` : `${(meters / 1000).toFixed(1)} km away`;
}

/** The ID to open an incident's analysis with: the server's incident ID when connected, the
 * on-device report ID in demo mode (simulated analysis). Null for planned work. */
export function analysisIncidentId(submission: Submission): string | null {
  if (submission.type !== 'incident') return null;
  if (isServerConfigured) return submission.serverIncidentId ?? null;
  return submission.id;
}
