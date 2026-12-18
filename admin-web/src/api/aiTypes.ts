/**
 * Response shapes of the central AI agent's endpoints (backend/app/schemas: intelligence,
 * decision_agent, prioritisation, escalation, impact_coordination, action_plan, work_conflict,
 * gis), limited to the fields the console reads. These are the server's stored results: the
 * console shows them and never computes or fills in an AI result of its own.
 */
import type {
  DepartmentCode,
  DepartmentRef,
  Incident,
  IncidentLifecycle,
  IncidentSituation,
  IncidentStatus,
  PlannedWorkStatus,
  PriorityLevel,
  RoleCode,
  Severity,
} from './types';

export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type ConfidenceLevel = 'HIGH' | 'MEDIUM' | 'LOW' | 'INSUFFICIENT_DATA';
export type ImpactStatus = 'CONFIRMED' | 'POTENTIAL' | 'UNVERIFIED' | 'UNKNOWN';
export type ReliabilityStatus = 'VERIFIED' | 'UNVERIFIED' | 'SIMULATED' | 'OUTDATED' | 'UNKNOWN';
export type RelationshipBasis = 'SPATIAL' | 'CONFIRMED' | 'ASSUMED' | 'SIMULATED';
export type ApprovalDecision = 'PENDING' | 'APPROVED' | 'REJECTED' | 'MODIFICATION_REQUESTED';
export type AnalysisReviewStatus = 'PENDING_REVIEW' | 'ACCEPTED' | 'CORRECTED' | 'REJECTED';
export type AnalysisState = 'COMPLETED' | 'INCOMPLETE' | 'PENDING' | 'FAILED' | 'NOT_ANALYSED' | 'RESTRICTED';
/** Department of a plan or decision action: one of the four, or the central coordinator. */
export type ActionDepartment = DepartmentCode | 'CENTRAL_COORDINATION';

export const INCIDENT_CATEGORIES = [
  'PIPELINE_LEAKAGE',
  'WATER_SUPPLY_DISRUPTION',
  'DRAINAGE_BLOCKAGE',
  'WATER_QUALITY_ISSUE',
  'ROAD_DAMAGE',
  'ROAD_EXCAVATION',
  'TRAFFIC_DISRUPTION',
  'TRAFFIC_SIGNAL_FAULT',
  'POWER_DISRUPTION',
  'ELECTRICAL_INFRASTRUCTURE_DAMAGE',
  'ELECTRICAL_MAINTENANCE',
  'STREETLIGHT_FAULT',
  'WASTE_OVERFLOW',
  'COLLECTION_DISRUPTION',
  'WASTE_FACILITY_ISSUE',
] as const;
export type IncidentCategory = (typeof INCIDENT_CATEGORIES)[number];

// ------------------------------------------------------------------ incident analysis

export interface ImpactEntity {
  entity_id: string;
  entity_type: string;
  reference: string;
  name: string;
  category: string;
  data_source: string;
  verification_status: string;
  reliability_status: ReliabilityStatus;
  simulated: boolean;
}

/** One step of the rule-based cascading impact analysis. Never a statement that it happened,
 * except CONFIRMED. `order` 1 is a direct impact, 2 a consequence of an order-1 impact, ... */
export interface CascadeImpact {
  impact_id: string;
  order: number;
  status: ImpactStatus;
  confidence_level: ConfidenceLevel;
  source: 'GIS' | 'DEPENDENCY_CONFIG' | 'RULE';
  rule_id: string | null;
  department: string | null;
  entity: ImpactEntity | null;
  relationship: string | null;
  basis: RelationshipBasis;
  distance_meters: number | null;
  path: string[];
  evidence: string[];
  explanation: string;
  verification_action: string | null;
}

export interface AnalysisResponse {
  analysis_id: string;
  incident_id: string;
  incident_number: string;
  analyzed_at: string;
  detected_category: IncidentCategory | 'UNKNOWN';
  category_source: 'INCIDENT_TYPE' | 'KEYWORDS' | 'AI' | 'NONE';
  classification: {
    category: IncidentCategory | 'UNKNOWN';
    department: DepartmentCode | null;
    source: string;
    matched_keywords: string[];
    explanation: string;
    notes: string[];
  };
  primary_department: DepartmentCode;
  affected_departments: { department: string; status: ImpactStatus; impact_ids: string[]; sources: string[] }[];
  confirmed_impacts: CascadeImpact[];
  potential_impacts: CascadeImpact[];
  unverified_impacts: CascadeImpact[];
  unknown_impacts: CascadeImpact[];
  risk_level: RiskLevel;
  risk: {
    level: RiskLevel;
    points: number;
    breakdown: { rule: string; points: number; detail: string }[];
    floors_applied: string[];
    emergency_indicators: string[];
    provisional: boolean;
    requires_immediate_human_review: boolean;
    explanation: string;
    note: string;
  };
  confidence_level: ConfidenceLevel;
  heuristic_confidence_score: number;
  confidence: { level: ConfidenceLevel; heuristic_score: number; score_label: string; reasons: string[] };
  requires_immediate_human_review: boolean;
  evidence: { type: string; source: string | null; detail: string }[];
  missing_information: { item: string; source: 'RULE' | 'AI' }[];
  recommended_verification_actions: { action: string; source: 'RULE' | 'AI'; impact_id: string | null; reason?: string | null }[];
  explanation: string;
  ai_interpretation: {
    status: 'SUCCEEDED' | 'REUSED' | 'NOT_CONFIGURED' | 'UNAVAILABLE' | 'INVALID_RESPONSE';
    label: string;
    model_name: string | null;
    error: string | null;
    result: Record<string, unknown> | null;
    notes: string[];
  };
  analysis_status: 'COMPLETED' | 'COMPLETED_WITHOUT_AI';
  model_name: string;
  requested_by: string | null;
  created_at: string;
  review: {
    status: AnalysisReviewStatus;
    reviewed_by: string | null;
    reviewed_at: string | null;
    reviewed_category: IncidentCategory | null;
    notes: string | null;
  };
}

// ------------------------------------------------------------------ central agent decision

export type ActionKind = 'ESCALATE' | 'VERIFY' | 'CONTAIN' | 'PROTECT' | 'COORDINATE' | 'SCHEDULE' | 'INFORM';
export type ActionPriority = 'IMMEDIATE' | 'HIGH' | 'MEDIUM' | 'LOW';

export interface DecisionImpact {
  impact_id: string;
  status: ImpactStatus;
  source: string;
  department: DepartmentCode | null;
  description: string;
  entity_reference: string | null;
  entity_name: string | null;
  entity_category: string | null;
  data_source: string | null;
  reliability_status: string | null;
  simulated: boolean;
  distance_meters: number | null;
  evidence: string[];
}

export interface DecisionEvidence {
  evidence_id: string;
  type: string;
  source: string | null;
  detail: string;
  reliability_status?: string | null;
  simulated?: boolean;
}

export interface DecisionMissingItem {
  item: string;
  kind: 'DATASET' | 'REPORT' | 'VERIFICATION' | 'ACCESS';
  source: 'RULE' | 'AI';
}

export interface DataReliability {
  overall: 'VERIFIED_DATA' | 'MIXED' | 'UNVERIFIED_DATA' | 'SIMULATED_DATA' | 'INSUFFICIENT_DATA';
  subject_reliability: string | null;
  records_by_reliability: Record<string, number>;
  simulated_records: string[];
  verified_records: number;
  explanation: string;
  notes: string[];
}

export interface OverlappingActivity {
  entity_type: 'PLANNED_WORK' | 'INCIDENT';
  entity_id: string;
  reference: string;
  title: string;
  department: DepartmentCode;
  status: string;
  distance_meters: number;
  planned_start: string | null;
  planned_end: string | null;
  reliability_status: string;
}

export interface DecisionResponse {
  decision_id: string;
  decision_type: 'INCIDENT_RESPONSE' | 'PLANNED_WORK_PREFLIGHT';
  agent: Record<string, string>;
  incident_id: string | null;
  planned_work_id: string | null;
  summary: string;
  primary_department: DepartmentCode;
  involved_departments: {
    department: DepartmentCode;
    role: 'PRIMARY' | 'COORDINATING' | 'VERIFY_ONLY';
    strongest_impact: ImpactStatus | null;
    reason: string;
    impact_ids: string[];
  }[];
  incident_understanding: {
    subject_type: 'INCIDENT' | 'PLANNED_WORK';
    reference: string;
    title: string;
    category: string;
    category_source: string;
    reported_department: DepartmentCode;
    severity: string | null;
    situation: string | null;
    location_available: boolean;
    location_description: string | null;
    problem_statement: string;
    ai_detected_problem?: string | null;
  };
  identified_impacts: DecisionImpact[];
  overlapping_activities: OverlappingActivity[];
  recommended_actions: {
    action_id: string;
    department: ActionDepartment;
    kind: ActionKind;
    action: string;
    reason: string;
    priority: ActionPriority;
    verification_required: boolean;
    depends_on?: string[];
  }[];
  supporting_evidence: DecisionEvidence[];
  data_reliability: DataReliability;
  conflicts: {
    conflict_id: string;
    departments: ActionDepartment[];
    description: string;
    reason: string;
    resolution_explanation: string;
    requires_human_review: boolean;
  }[];
  risk_level: RiskLevel;
  risk_explanation: string;
  confidence_level: ConfidenceLevel;
  confidence_explanation: string;
  missing_information: DecisionMissingItem[];
  immediate_review_required: boolean;
  human_review_reasons: string[];
  ai_explanation: {
    status: 'SUCCEEDED' | 'NOT_CONFIGURED' | 'UNAVAILABLE' | 'INVALID_RESPONSE';
    label: string;
    model_name: string | null;
    error: string | null;
    summary: string | null;
    considerations?: string[];
    cautions?: string[];
  };
  generated_at: string;
  requested_by: string | null;
  model_name: string;
  review: { status: ApprovalDecision };
}

/** GET /intelligence/incidents/{id}/analysis */
export interface IncidentAnalysisStatus {
  incident: Incident;
  state: 'COMPLETED' | 'PENDING' | 'FAILED' | 'NOT_ANALYSED' | 'RESTRICTED';
  message: string;
  analysis: AnalysisResponse | null;
  last_event_at: string | null;
  can_request_analysis: boolean;
  poll_after_seconds: number | null;
  decision?: DecisionResponse | null;
}

/** GET /intelligence/incidents/{id}/analyses */
export interface AnalysisHistoryItem {
  analysis_id: string;
  analysis_status: 'COMPLETED' | 'COMPLETED_WITHOUT_AI';
  ai_status: string;
  detected_category: string;
  risk_level: RiskLevel;
  review: AnalysisResponse['review'];
  created_at: string;
}

/** GET /decision-agent/incidents/{id}/decisions */
export interface DecisionHistoryItem {
  decision_id: string;
  summary: string;
  involved_departments: DepartmentCode[];
  risk_level: RiskLevel;
  actions: number;
  ai_status: string;
  review: { status: ApprovalDecision };
  generated_at: string;
}

/** GET /decision-agent/incidents: an incident with the state of its AI analysis and decision. */
export interface MultiIncidentItem {
  incident: Incident;
  lifecycle: IncidentLifecycle;
  analysis_state: AnalysisState;
  analysis_message: string;
  analysis: {
    analysis_id: string;
    detected_category: string | null;
    risk_level: RiskLevel | null;
    confidence_level: ConfidenceLevel | null;
    requires_immediate_human_review: boolean | null;
    review_status: AnalysisReviewStatus | null;
    stale: boolean;
  } | null;
  latest_decision: { decision_id: string; generated_at: string | null; risk_level: RiskLevel; review_status: ApprovalDecision; actions: number } | null;
  possible_duplicates: { incident_id: string; incident_number: string }[];
  ready_for_decision: boolean;
}

// ------------------------------------------------------------------ prioritisation

export type PriorityFactorKey =
  | 'severity'
  | 'human_safety'
  | 'affected_population'
  | 'critical_facilities'
  | 'cross_department'
  | 'urgency'
  | 'infrastructure_dependencies';

export interface PriorityFactor {
  factor: PriorityFactorKey;
  label: string;
  status: 'KNOWN' | 'PARTIAL' | 'UNKNOWN';
  value: number | null;
  weight: number;
  points: number;
  max_points: number;
  upper_points: number;
  sources: string[];
  evidence: string[];
  explanation: string;
  unknown_reason: string | null;
}

export interface FactorContribution extends PriorityFactor {
  share_of_score: number;
}

export interface SafetyRule {
  rule_id: string;
  minimum_level: PriorityLevel;
  raised_from: PriorityLevel | null;
  effect: 'RAISED' | 'NO_CHANGE';
  reason: string;
}

export type EscalationLevel = 'EMERGENCY' | 'URGENT';

export interface EscalationRule {
  rule_id: string;
  level: EscalationLevel;
  reason: string;
  basis: 'REPORT' | 'RECORDED_DATA' | 'COMPUTED_PRIORITY' | 'MISSING_DATA';
  evidence: string[];
}

export interface EscalationAssessment {
  escalate: boolean;
  level: EscalationLevel | null;
  rules: EscalationRule[];
  human_safety_risk: boolean;
  caveats: string[];
  note: string;
}

export interface DataIssue {
  kind: 'MISSING' | 'OUTDATED' | 'UNRELIABLE';
  subject: string;
  detail: string;
  affects: string[];
  points_at_stake: number | null;
}

export interface RankingConfidence {
  level: ConfidenceLevel;
  heuristic_score: number;
  evidence_coverage: number;
  reasons: string[];
  note: string;
}

export interface OverrideBlock {
  override_id: string;
  priority_level: PriorityLevel;
  reason: string;
  overridden_by: string;
  overridden_by_role: RoleCode;
  created_at: string;
}

export interface IncidentSnapshot {
  incident_id: string;
  incident_number: string;
  title: string;
  department: DepartmentCode;
  status: IncidentStatus;
  severity: Severity;
  situation: IncidentSituation | null;
  reported_at: string;
}

/** One entry of a prioritisation run, in rank order. */
export interface PriorityEntry {
  rank: number;
  incident: IncidentSnapshot;
  /** The computed level. */
  priority_level: PriorityLevel;
  /** The level that ranks the incident: an active override, else the computed level. */
  effective_level?: PriorityLevel | null;
  override?: OverrideBlock | null;
  score: number;
  score_upper: number;
  score_level: PriorityLevel;
  potential_level: PriorityLevel;
  factors: PriorityFactor[];
  rules_applied: SafetyRule[];
  needs_assessment: boolean;
  assessment_reasons: string[];
  confidence: RankingConfidence;
  analysis_state: AnalysisState;
  data_issues?: DataIssue[];
  escalation?: EscalationAssessment | null;
  possible_duplicates: string[];
  ranking_reason: string;
  reasoning: string[];
}

export interface PrioritisationRunSummary {
  run_id: string;
  generated_at: string;
  requested_by: string | null;
  filtered: boolean;
  incident_count: number;
  level_counts: Record<string, number>;
  engine_version: string;
}

export interface PrioritisationRunFull extends PrioritisationRunSummary {
  agent: Record<string, string>;
  score_note: string;
  items: PriorityEntry[];
  total: number;
  limit: number;
  offset: number;
  notes: string[];
}

export interface EscalationOut {
  escalation_id: string;
  incident_id: string;
  level: EscalationLevel;
  status: 'OPEN' | 'ACKNOWLEDGED' | 'SUPERSEDED';
  trigger: 'PRIORITISATION' | 'ANALYSIS' | 'SUBMISSION';
  rules: EscalationRule[];
  human_safety_risk: boolean;
  priority_level: PriorityLevel;
  score: number;
  caveats: string[];
  evidence_hidden: boolean;
  evidence_note: string | null;
  created_at: string;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  acknowledgement_note: string | null;
}

export interface EmergencyList {
  items: { incident: IncidentSnapshot; escalation: EscalationOut; override: OverrideBlock | null }[];
  total: number;
  limit: number;
  offset: number;
  open_counts: Record<string, number>;
  notes: string[];
}

export interface PriorityExplanation {
  incident: IncidentSnapshot;
  current_status: IncidentStatus;
  run: PrioritisationRunSummary;
  computed_level: PriorityLevel;
  effective_level: PriorityLevel;
  override: OverrideBlock | null;
  score: number;
  score_upper: number;
  potential_level: PriorityLevel;
  summary: string[];
  contributions: FactorContribution[];
  rules_applied: SafetyRule[];
  escalation_assessment: EscalationAssessment | null;
  escalation: EscalationOut | null;
  data_issues: DataIssue[];
  confidence: RankingConfidence;
  rank: number;
  ranking_reason: string;
  ai_explanation: {
    label: string;
    status: 'SUCCEEDED' | 'NOT_CONFIGURED' | 'NOT_REQUESTED' | 'UNAVAILABLE' | 'INVALID_RESPONSE';
    model_name: string | null;
    error: string | null;
    summary: string | null;
    key_points: string[];
    data_cautions: string[];
    cached: boolean;
  };
  score_note: string;
  notes: string[];
}

export interface PriorityOverrideOut {
  override_id: string;
  incident_id: string;
  priority_level: PriorityLevel;
  reason: string;
  overridden_by: string;
  overridden_by_role: RoleCode;
  computed_level: PriorityLevel | null;
  created_at: string;
  active: boolean;
  cleared_at: string | null;
  cleared_by: string | null;
  clear_reason: string | null;
}

export interface PriorityHistory {
  incident_id: string;
  incident_number: string;
  current: {
    computed_level: PriorityLevel | null;
    effective_level: PriorityLevel | null;
    score: number | null;
    prioritised_at: string | null;
    override: OverrideBlock | null;
  };
  changes: {
    change_id: string;
    change_type: 'COMPUTED' | 'OVERRIDE_SET' | 'OVERRIDE_CLEARED';
    from_level: PriorityLevel | null;
    to_level: PriorityLevel | null;
    score: number | null;
    reason: string;
    changed_by: string | null;
    created_at: string;
  }[];
  total: number;
  overrides: PriorityOverrideOut[];
  escalations: EscalationOut[];
}

// ------------------------------------------------------------------ cross-department impacts

export type FindingClass = 'VERIFIED_DEPENDENCY' | 'SPATIAL_PROXIMITY' | 'POSSIBLE_IMPACT' | 'UNKNOWN';
export type DepartmentRelevance =
  | 'PRIMARY'
  | 'POTENTIALLY_AFFECTED'
  | 'LINKED_BY_DEPENDENCY'
  | 'NEARBY_ONLY'
  | 'UNDETERMINED'
  | 'NOT_INDICATED';
export type ClassCounts = Record<FindingClass, number>;

export interface EntityRef {
  entity_type: 'INFRASTRUCTURE_ASSET' | 'PLACE';
  entity_id: string;
  reference: string;
  name: string;
  category: string;
  department: DepartmentCode | null;
  data_source: string;
  reliability_status: string;
  simulated: boolean;
  verification_status: string;
}

export interface Finding {
  finding_id: string;
  finding_class: FindingClass;
  department: DepartmentCode | null;
  departments: DepartmentCode[];
  cross_department: boolean;
  statement: string;
  subject: EntityRef | null;
  related: EntityRef | null;
  relationship: { type: string; basis: RelationshipBasis; distance_meters?: number | null; path?: string[] } | null;
  connection_established: boolean;
  support_level: 'SUPPORTED' | 'UNVERIFIED' | null;
  unknown_reason: string | null;
  data_basis: 'REAL' | 'SIMULATED' | 'MIXED' | 'NONE';
  critical_facility: boolean;
  sensitive_facility: boolean;
  evidence: { kind: string; detail: string; source?: string | null }[];
  verification_action: string | null;
}

export interface DepartmentAssessment {
  department: DepartmentCode;
  name: string;
  is_primary: boolean;
  relevance: DepartmentRelevance;
  potentially_relevant: boolean;
  strongest_evidence: FindingClass | 'NONE';
  reason: string;
  reasons: string[];
  counts: ClassCounts;
  finding_ids: string[];
  data_coverage: { visible_assets: number; real_assets: number; simulated_assets: number };
}

export interface CriticalFacility {
  finding_id: string;
  name: string;
  category: string;
  distance_meters: number | null;
  critical: boolean;
  sensitive: boolean;
  data_source: string;
  simulated: boolean;
}

export interface CoordinationOut {
  coordination_id: string;
  incident_id: string;
  incident: {
    incident_id: string;
    reference: string;
    title: string;
    category: string;
    department: DepartmentCode;
    reliability_status: string;
    location_available: boolean;
  };
  primary_department: DepartmentCode;
  departments: DepartmentAssessment[];
  findings: Finding[];
  critical_facilities: CriticalFacility[];
  counts: ClassCounts;
  data_basis: { real_records: number; simulated_records: number; by_data_source: Record<string, number> };
  summary: string;
  attribution: string | null;
  notes: string[];
  requested_by: string | null;
  created_at: string;
}

export interface CoordinationSummary {
  coordination_id: string;
  incident_id: string;
  incident_reference: string;
  primary_department: DepartmentCode;
  relevant_departments: DepartmentCode[];
  counts: ClassCounts;
  location_available: boolean;
  uses_simulated_data: boolean;
  summary: string;
  created_at: string;
}

// ------------------------------------------------------------------ action plans

export type ActionPlanStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'MODIFICATION_REQUESTED'
  | 'UNDER_EXECUTION'
  | 'COMPLETED'
  | 'SUPERSEDED'
  | 'CANCELLED';

export interface PlanSubject {
  type: 'INCIDENT' | 'PLANNED_WORK';
  id: string;
  reference: string;
  title: string;
  department: DepartmentCode;
  planned_start?: string | null;
  planned_end?: string | null;
}

export type ScheduleTiming = 'IMMEDIATE' | 'WITHIN_RESPONSE_TARGET' | 'BEFORE_WORK_START' | 'DURING_WORK_WINDOW' | 'TO_BE_SCHEDULED';

export interface PlanAction {
  action_id: string;
  sequence: number;
  stage: number;
  department: ActionDepartment;
  kind: ActionKind;
  description: string;
  reason: string;
  priority: ActionPriority;
  depends_on?: string[];
  verification_required: boolean;
  verification_requirement?: string | null;
  schedule: { timing: ScheduleTiming; not_before?: string | null; target_by?: string | null; after_actions?: string[]; basis: string };
  executable: boolean;
  instructions?: string | null;
  source?: 'AGENT' | 'ADMINISTRATOR';
}

export interface PlanDocument {
  subject: PlanSubject;
  title: string;
  incident_summary: string;
  problem_statement: string;
  recommended_priority: {
    level: PriorityLevel;
    source: 'OVERRIDE' | 'PRIORITISATION' | 'DECISION_RISK';
    rank?: number | null;
    score?: number | null;
    override_reason?: string | null;
    emergency: boolean;
    escalation_level?: string | null;
    reasons: string[];
  };
  priority_explanation: string;
  risk_level: RiskLevel;
  confidence_level: ConfidenceLevel;
  participating_departments: { department: DepartmentCode; role: 'PRIMARY' | 'COORDINATING' | 'VERIFY_ONLY'; reason: string; action_ids: string[] }[];
  actions: PlanAction[];
  execution_order: string[];
  proposed_schedule: {
    basis: 'POLICY_RESPONSE_TARGET' | 'PLANNED_WORK_WINDOW';
    response_target_hours?: number | null;
    starts_at?: string | null;
    respond_by?: string | null;
    work_start?: string | null;
    work_end?: string | null;
    notes: string[];
  };
  alternatives: { alternative_id: string; description: string; protects: string[]; compromises: string[]; recommended: boolean }[];
  risks_and_precautions: { risk_id: string; description: string; precaution?: string | null; source?: 'RULE' | 'AI' }[];
  supporting_evidence: DecisionEvidence[];
  missing_information: DecisionMissingItem[];
  data_reliability: DataReliability;
  resources: { status?: 'UNKNOWN'; note: string };
  administrator_instructions?: string[];
  generation: { agent: Record<string, string>; decision_id: string; ai_status: string; ai_summary?: string | null; generated_at: string };
  validation: { valid: boolean; errors: string[]; warnings: string[]; validated_at: string };
}

export interface PlanOut {
  plan_id: string;
  plan_number: string;
  status: ActionPlanStatus;
  version: number;
  incident_id: string | null;
  planned_work_id: string | null;
  priority_level: PriorityLevel | null;
  participating_departments: DepartmentCode[];
  created_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  generated_at: string;
  updated_at: string;
  plan: PlanDocument;
}

export interface PlanSummary {
  plan_id: string;
  plan_number: string;
  status: ActionPlanStatus;
  version: number;
  title: string;
  subject: PlanSubject;
  priority_level: PriorityLevel | null;
  emergency: boolean;
  participating_departments: DepartmentCode[];
  actions: number;
  valid: boolean;
  warnings: number;
  generated_at: string;
  updated_at: string;
}

export interface PlanHistory {
  plan_id: string;
  plan_number: string;
  current_version: number;
  status: ActionPlanStatus;
  versions: {
    version: number;
    change_type: 'GENERATED' | 'REGENERATED' | 'MODIFIED' | 'REVISED';
    created_by: string | null;
    reason: string | null;
    created_at: string;
    content: PlanDocument;
  }[];
  approvals: {
    approval_id: string;
    decision: ApprovalDecision;
    reviewed_by: string | null;
    comments: string | null;
    created_at: string;
    reviewed_at: string | null;
  }[];
}

// ------------------------------------------------------------------ planned-work conflicts

export type ConflictStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'DISMISSED' | 'CLEARED';
export type ConflictResolution = 'RESCHEDULED' | 'COMBINED' | 'COORDINATED' | 'ACCEPTED';

export interface ConflictOut {
  conflict_id: string;
  certainty: 'CONFIRMED' | 'POTENTIAL';
  status: ConflictStatus;
  severity: Severity;
  conflict_types: string[];
  confirmed_types: string[];
  cross_department: boolean;
  uses_simulated_data: boolean;
  works: {
    id: string;
    reference: string;
    title: string;
    department: string;
    status: PlannedWorkStatus;
    planned_start: string;
    planned_end: string;
    end_known: boolean;
    work_type: string;
    coordination_requirements: string[];
  }[];
  time: { relation: 'OVERLAP' | 'SEQUENCE'; start: string | null; end: string | null; ongoing: boolean; gap_hours: number | null };
  distance_m: number | null;
  grounds: {
    type: string;
    certainty: 'CONFIRMED' | 'POTENTIAL';
    basis: string;
    explanation: string;
    evidence: string[];
    not_confirmed_because: string[];
    caveats: string[];
    data_basis: 'REAL' | 'SIMULATED' | 'MIXED' | null;
  }[];
  explanation: { summary: string; why: string[]; unconfirmed_because: string[]; proximity_note: string | null };
  alternatives: {
    alternative_id: string;
    kind: string;
    work_reference: string;
    proposed_start: string;
    proposed_end: string;
    reason: string;
    caveats: string[];
  }[];
  alternatives_note: string | null;
  status_changed_at: string | null;
  status_changed_by: string | null;
  status_note: string | null;
  resolution: ConflictResolution | null;
  last_detected_at: string;
}

// ------------------------------------------------------------------ GIS

export type AssetCategory =
  | 'WATER_PIPELINE'
  | 'WATER_ASSET'
  | 'ROAD'
  | 'ELECTRICITY_LINE'
  | 'ELECTRICITY_ASSET'
  | 'WASTE_ROUTE'
  | 'WASTE_FACILITY'
  | 'DRAINAGE';
export type PlaceCategory = 'SCHOOL' | 'COLLEGE' | 'HOSPITAL' | 'PARK' | 'HOTEL' | 'PUBLIC_FACILITY';
export type AssetVerificationStatus = 'UNVERIFIED' | 'VERIFIED' | 'DISPUTED' | 'OUTDATED';

export interface AssetFeature {
  type?: 'Feature';
  id: string;
  /** GeoJSON geometry (Point, LineString, Polygon, Multi*) in EPSG:4326. */
  geometry: GeoJSON.Geometry | null;
  properties: {
    id: string;
    asset_code: string;
    name: string;
    category: AssetCategory;
    department_code: DepartmentCode;
    description: string | null;
    data_source: string;
    simulated: boolean;
    data_reliability: 'HIGH' | 'MEDIUM' | 'LOW' | 'UNKNOWN';
    verification_status: AssetVerificationStatus;
    latitude: number | null;
    longitude: number | null;
    distance_m: number | null;
  };
}

export interface AssetFeatureCollection {
  type?: 'FeatureCollection';
  features: AssetFeature[];
  total: number;
  limit: number;
  offset: number;
  attribution?: string | null;
}

export interface NearbyAssets {
  features: AssetFeature[];
  attribution?: string | null;
}

export interface PlaceMarker {
  id: string;
  name: string;
  category: PlaceCategory;
  latitude: number;
  longitude: number;
  distance_m: number;
  address: string | null;
  data_source: string;
}

export interface NearbyPlaces {
  items: PlaceMarker[];
  attribution?: string | null;
}

export interface IncidentMarker {
  id: string;
  incident_number: string;
  title: string;
  department: DepartmentRef;
  severity: Severity;
  status: IncidentStatus;
  latitude: number;
  longitude: number;
  reported_at: string;
}

/** GET /urban-state/entities (planned work markers on the map) */
export interface UrbanEntity {
  entity_id: string;
  entity_type: string;
  reference: string;
  name: string;
  category: string;
  department: DepartmentRef;
  status: string | null;
  is_active: boolean;
  location: { latitude: number; longitude: number } | null;
  data_source: string;
  verification_status: string;
  reliability: { status: ReliabilityStatus; simulated: boolean; reasons: string[] };
  planned_start?: string | null;
  planned_end?: string | null;
}

export interface Listing<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type { IncidentLifecycle };

/** POST /action-plans/{id}/modify */
export interface PlanActionEdit {
  action_id: string;
  description?: string;
  department?: ActionDepartment;
  priority?: ActionPriority;
  instructions?: string;
  remove?: boolean;
}
export interface PlanModification {
  reason: string;
  actions: PlanActionEdit[];
}
