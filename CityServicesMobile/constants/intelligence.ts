import type { Appearance } from '@/constants/statusAppearance';
import type { Department } from '@/types/department';
import type {
  AiStatus,
  AnalysisState,
  ConfidenceLevel,
  ImpactStatus,
  ResultSource,
  ReviewStatus,
  RiskLevel,
  ServerDepartmentCode,
} from '@/types/intelligence';

/** Server department codes, in the app's usual order. */
export const serverDepartmentCodes: ServerDepartmentCode[] = [
  'WATER',
  'ROADS_TRAFFIC',
  'ELECTRICITY',
  'WASTE_MANAGEMENT',
];

export const departmentForCode: Record<ServerDepartmentCode, Department> = {
  WATER: 'Water Management',
  ROADS_TRAFFIC: 'Roads & Traffic',
  ELECTRICITY: 'Electricity',
  WASTE_MANAGEMENT: 'Waste Management',
};

export const codeForDepartment: Record<Department, ServerDepartmentCode> = {
  'Water Management': 'WATER',
  'Roads & Traffic': 'ROADS_TRAFFIC',
  Electricity: 'ELECTRICITY',
  'Waste Management': 'WASTE_MANAGEMENT',
};

export function isServerDepartment(code: string | null | undefined): code is ServerDepartmentCode {
  return code != null && code in departmentForCode;
}

/** Display name for a server department code; unknown codes are shown as they are. */
export function departmentLabel(code: string | null | undefined): string {
  if (!code) return 'Not determined';
  return isServerDepartment(code) ? departmentForCode[code] : humanize(code);
}

/** PIPELINE_LEAKAGE -> "Pipeline leakage". */
export function humanize(code: string): string {
  const text = code.replace(/_/g, ' ').toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const riskAppearance: Record<RiskLevel, Appearance> = {
  LOW: { label: 'Low risk', color: 'success', subtleColor: 'successSubtle' },
  MEDIUM: { label: 'Medium risk', color: 'warning', subtleColor: 'warningSubtle' },
  HIGH: { label: 'High risk', color: 'error', subtleColor: 'errorSubtle' },
  CRITICAL: { label: 'Critical risk', color: 'textInverse', subtleColor: 'error' },
};

export const confidenceAppearance: Record<ConfidenceLevel, Appearance> = {
  HIGH: { label: 'High confidence', color: 'success', subtleColor: 'successSubtle' },
  MEDIUM: { label: 'Medium confidence', color: 'primary', subtleColor: 'primarySubtle' },
  LOW: { label: 'Low confidence', color: 'warning', subtleColor: 'warningSubtle' },
  INSUFFICIENT_DATA: {
    label: 'Insufficient data',
    color: 'textSecondary',
    subtleColor: 'surfaceMuted',
  },
};

export const impactStatusAppearance: Record<ImpactStatus, Appearance> = {
  CONFIRMED: { label: 'Confirmed', color: 'error', subtleColor: 'errorSubtle' },
  POTENTIAL: { label: 'Possible', color: 'warning', subtleColor: 'warningSubtle' },
  UNVERIFIED: {
    label: 'Possible · unverified data',
    color: 'primary',
    subtleColor: 'primarySubtle',
  },
  UNKNOWN: { label: 'Unknown', color: 'textSecondary', subtleColor: 'surfaceMuted' },
};

/** How a department is affected, by the strongest status among its impacts. */
export const departmentImpactText: Record<ImpactStatus, string> = {
  CONFIRMED: 'Confirmed impact',
  POTENTIAL: 'Possible impact, needs verification',
  UNVERIFIED: 'Possible impact based on unverified or simulated data',
  UNKNOWN: 'Cannot tell from the report; more information needed',
};

export const analysisStateAppearance: Record<AnalysisState, Appearance> = {
  COMPLETED: { label: 'Analysis complete', color: 'success', subtleColor: 'successSubtle' },
  PENDING: { label: 'Analysing…', color: 'primary', subtleColor: 'primarySubtle' },
  FAILED: { label: 'Analysis failed', color: 'error', subtleColor: 'errorSubtle' },
  NOT_ANALYSED: { label: 'Not analysed', color: 'textSecondary', subtleColor: 'surfaceMuted' },
  RESTRICTED: {
    label: 'Not available to you',
    color: 'textSecondary',
    subtleColor: 'surfaceMuted',
  },
};

export const reviewAppearance: Record<ReviewStatus, Appearance> = {
  PENDING_REVIEW: {
    label: 'Awaiting admin review',
    color: 'warning',
    subtleColor: 'warningSubtle',
  },
  ACCEPTED: { label: 'Accepted by admin', color: 'success', subtleColor: 'successSubtle' },
  CORRECTED: { label: 'Corrected by admin', color: 'primary', subtleColor: 'primarySubtle' },
  REJECTED: { label: 'Rejected by admin', color: 'error', subtleColor: 'errorSubtle' },
};

export const sourceAppearance: Record<ResultSource | 'SIMULATED', Appearance> = {
  SIMULATED: { label: 'Simulated', color: 'warning', subtleColor: 'warningSubtle' },
  AI: { label: 'AI-generated', color: 'secondary', subtleColor: 'secondarySubtle' },
  RULE: { label: 'Rule-based', color: 'textSecondary', subtleColor: 'surfaceMuted' },
};

/** What happened to the Gemini step of an analysis. */
export const aiStatusText: Record<AiStatus, string> = {
  SUCCEEDED: 'Interpreted by Gemini for this analysis.',
  REUSED: 'Gemini interpretation reused from an earlier analysis of the same report.',
  NOT_CONFIGURED: 'Gemini is not configured on the server, so only the rule-based analysis ran.',
  UNAVAILABLE: 'Gemini could not be reached, so only the rule-based analysis ran.',
  SIMULATED:
    'PROTOTYPE SIMULATION: computed on this phone from the report, no Gemini call and no server.',
  INVALID_RESPONSE:
    "Gemini's answer failed validation and was discarded; rule-based analysis only.",
};

export const categorySourceText: Record<string, string> = {
  INCIDENT_TYPE: 'Rule-based, from the reported category',
  KEYWORDS: 'Rule-based, from keywords in the report',
  AI: 'Suggested by the AI (the rules found no category)',
  NONE: 'Not determined',
};
