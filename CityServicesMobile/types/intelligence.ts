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
  /** The central agent's latest coordinated decision visible to the user, if one was run. */
  decision?: AgentDecision | null;
}

/* ------------------------------------------------------------------------------------------
 * Central decision agent (UrbanATCDecisionAgent), backend/app/schemas/decision_agent.py.
 * Recommendations only: nothing in a decision has been executed.
 * ---------------------------------------------------------------------------------------- */

/** One of the four departments, or the central administrator. */
export type ActionOwner = ServerDepartmentCode | 'CENTRAL_COORDINATION';
export type ActionPriority = 'IMMEDIATE' | 'HIGH' | 'MEDIUM' | 'LOW';

export interface AgentRecommendedAction {
  action_id: string;
  department: ActionOwner;
  kind: 'ESCALATE' | 'VERIFY' | 'CONTAIN' | 'PROTECT' | 'COORDINATE' | 'SCHEDULE' | 'INFORM';
  action: string;
  reason: string;
  priority: ActionPriority;
  /** The priority criterion the action serves, e.g. LIFE_SAFETY. */
  priority_rule: string;
  supporting_evidence: string[];
  evidence_refs: string[];
  verification_required: boolean;
  verification_requirement: string | null;
  /** Actions to complete first (from conflict resolution). */
  depends_on: string[];
  source: 'RULE';
  status: 'RECOMMENDED';
}

export interface AgentInvolvedDepartment {
  department: ServerDepartmentCode;
  /** PRIMARY owns it; COORDINATING: real data supports an impact; VERIFY_ONLY: only
   * simulated or unverified data suggests one, so it is asked to confirm, not to act. */
  role: 'PRIMARY' | 'COORDINATING' | 'VERIFY_ONLY';
  strongest_impact: ImpactStatus | null;
  reason: string;
  impact_ids: string[];
}

export interface AgentConflict {
  conflict_id: string;
  rule_id: string;
  departments: ActionOwner[];
  action_ids: string[];
  description: string;
  reason: string;
  options: { option_id: string; description: string; protects: string[]; compromises: string[] }[];
  recommended_option_id: string;
  resolution_explanation: string;
  requires_human_review: boolean;
}

export interface AgentDecision {
  decision_id: string;
  decision_type: 'INCIDENT_RESPONSE' | 'PLANNED_WORK_PREFLIGHT';
  incident_id: string | null;
  planned_work_id: string | null;
  summary: string;
  primary_department: ServerDepartmentCode;
  involved_departments: AgentInvolvedDepartment[];
  recommended_actions: AgentRecommendedAction[];
  supporting_evidence: {
    evidence_id: string;
    type: string;
    source: string | null;
    detail: string;
    simulated: boolean;
  }[];
  data_reliability: {
    overall: 'VERIFIED_DATA' | 'MIXED' | 'UNVERIFIED_DATA' | 'SIMULATED_DATA' | 'INSUFFICIENT_DATA';
    simulated_records: string[];
    explanation: string;
  };
  conflicts: AgentConflict[];
  risk_level: RiskLevel;
  risk_explanation: string;
  confidence_level: ConfidenceLevel;
  confidence_explanation: string;
  missing_information: {
    item: string;
    kind: 'DATASET' | 'REPORT' | 'VERIFICATION' | 'ACCESS';
    source: ResultSource;
  }[];
  human_review_required: true;
  immediate_review_required: boolean;
  human_review_reasons: string[];
  execution_status: 'NOT_EXECUTED';
  ai_explanation: {
    status: 'SUCCEEDED' | 'NOT_CONFIGURED' | 'UNAVAILABLE' | 'INVALID_RESPONSE';
    label: string;
    summary: string | null;
    action_rationales: Record<string, string>;
    cautions: string[];
  };
  model_name: string;
  review: { status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'MODIFICATION_REQUESTED' };
  generated_at: string;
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
