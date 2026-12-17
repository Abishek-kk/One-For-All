/**
 * Urban ATC incident intelligence, exactly as the FastAPI server returns it
 * (backend/app/schemas/intelligence.py). Field names are kept in the server's snake_case so
 * nothing is renamed or reinterpreted on the way to the screen.
 */

export type ServerDepartmentCode = 'WATER' | 'ROADS_TRAFFIC' | 'ELECTRICITY' | 'WASTE_MANAGEMENT';
export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type ConfidenceLevel = 'HIGH' | 'MEDIUM' | 'LOW' | 'INSUFFICIENT_DATA';
/** CONFIRMED: supported by verified data. POTENTIAL: possible. UNVERIFIED: possible, but the
 * data behind it is unverified or simulated. UNKNOWN: cannot be judged from the report. */
export type ImpactStatus = 'CONFIRMED' | 'POTENTIAL' | 'UNVERIFIED' | 'UNKNOWN';
export type AnalysisState = 'COMPLETED' | 'PENDING' | 'FAILED' | 'NOT_ANALYSED' | 'RESTRICTED';
export type AnalysisStatus = 'COMPLETED' | 'COMPLETED_WITHOUT_AI';
export type ReviewStatus = 'PENDING_REVIEW' | 'ACCEPTED' | 'CORRECTED' | 'REJECTED';
export type AiStatus =
  | 'SUCCEEDED'
  | 'REUSED'
  | 'NOT_CONFIGURED'
  | 'UNAVAILABLE'
  | 'INVALID_RESPONSE'
  /** Prototype simulation on the device (demo mode); no Gemini call. */
  | 'SIMULATED';
export type ResultSource = 'RULE' | 'AI';

export interface ServerIncident {
  id: string;
  incident_number: string;
  title: string;
  description: string;
  incident_type: string;
  department: { id: string; code: ServerDepartmentCode; name: string };
  status: string;
  severity: string;
  situation: string | null;
  location_description: string | null;
  latitude: number;
  longitude: number;
  reported_at: string;
  updated_at: string;
}

export interface ImpactEntity {
  entity_id: string;
  entity_type: string;
  reference: string;
  name: string;
  category: string;
  data_source: string;
  verification_status: string;
  reliability_status: string;
  simulated: boolean;
}

export interface CascadeImpact {
  impact_id: string;
  /** 1 = direct (near the incident), 2+ = knock-on. */
  order: number;
  status: ImpactStatus;
  confidence_level: ConfidenceLevel;
  source: 'GIS' | 'DEPENDENCY_CONFIG' | 'RULE';
  rule_id: string | null;
  department: string | null;
  entity: ImpactEntity | null;
  relationship: string | null;
  basis: string;
  distance_meters: number | null;
  /** References from the incident to the affected entity. */
  path: string[];
  evidence: string[];
  explanation: string;
  verification_action: string | null;
}

export interface AffectedDepartment {
  department: string;
  status: ImpactStatus;
  impact_ids: string[];
  sources: string[];
}

export interface RiskAssessment {
  level: RiskLevel;
  points: number;
  breakdown: { rule: string; points: number; detail: string }[];
  floors_applied: string[];
  emergency_indicators: string[];
  provisional: boolean;
  requires_immediate_human_review: boolean;
  explanation: string;
  note: string;
}

export interface ConfidenceAssessment {
  level: ConfidenceLevel;
  heuristic_score: number;
  score_label: string;
  factors: Record<string, { value: number; weight: number }>;
  reasons: string[];
}

export interface AiInterpretationResult {
  detected_problem: string;
  primary_department: string;
  incident_category: string;
  possible_affected_departments: string[];
  keywords: string[];
  mentioned_affected_services: string[];
  potential_consequences: string[];
  missing_information: string[];
  clarification_questions: string[];
}

export interface AiInterpretation {
  status: AiStatus;
  label: string;
  model_name: string | null;
  reused_from_analysis_id: string | null;
  error: string | null;
  result: AiInterpretationResult | null;
  notes: string[];
}

export interface RecommendedAction {
  action: string;
  source: ResultSource;
  impact_id: string | null;
  /** Absent in analyses stored before the server added it. */
  reason?: string | null;
  evidence?: string[];
}

export interface IncidentAnalysis {
  analysis_id: string;
  incident_id: string;
  incident_number: string;
  analyzed_at: string;
  detected_category: string;
  category_source: 'INCIDENT_TYPE' | 'KEYWORDS' | 'AI' | 'NONE';
  classification: {
    category: string;
    department: string | null;
    source: string;
    matched_keywords: string[];
    explanation: string;
    notes: string[];
  };
  primary_department: ServerDepartmentCode;
  affected_departments: AffectedDepartment[];
  confirmed_impacts: CascadeImpact[];
  potential_impacts: CascadeImpact[];
  unverified_impacts: CascadeImpact[];
  unknown_impacts: CascadeImpact[];
  risk_level: RiskLevel;
  risk: RiskAssessment;
  confidence_level: ConfidenceLevel;
  /** Prototype heuristic, not a calibrated probability. */
  heuristic_confidence_score: number;
  confidence: ConfidenceAssessment;
  requires_immediate_human_review: boolean;
  evidence: { type: string; source: string | null; detail: string }[];
  missing_information: { item: string; source: ResultSource }[];
  recommended_verification_actions: RecommendedAction[];
  explanation: string;
  ai_interpretation: AiInterpretation;
  analysis_status: AnalysisStatus;
  model_name: string;
  /** Null when Urban ATC ran it automatically after submission. */
  requested_by: string | null;
  created_at: string;
  review: {
    status: ReviewStatus;
    reviewed_at: string | null;
    reviewed_category: string | null;
    notes: string | null;
  };
}

/** GET /intelligence/incidents/{id}/analysis */
export interface IncidentAnalysisView {
  incident: ServerIncident;
  state: AnalysisState;
  message: string;
  analysis: IncidentAnalysis | null;
  last_event_at: string | null;
  can_request_analysis: boolean;
  poll_after_seconds: number | null;
  /** Prototype simulation computed on the device, not a server result. */
  simulated?: boolean;
}

/** GET /intelligence/analyses/recent */
export interface RecentAnalysisItem {
  incident_id: string;
  incident_number: string;
  title: string;
  department: ServerDepartmentCode;
  incident_status: string;
  state: 'COMPLETED' | 'PENDING';
  analysis_id: string | null;
  analysis_status: AnalysisStatus | null;
  ai_status: AiStatus | null;
  review_status: ReviewStatus | null;
  risk_level: RiskLevel | null;
  confidence_level: ConfidenceLevel | null;
  requires_immediate_human_review: boolean | null;
  /** Primary department first, then those with a confirmed, possible or unverified impact. */
  affected_departments: string[];
  updated_at: string;
  simulated?: boolean;
}
