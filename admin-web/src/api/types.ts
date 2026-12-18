/**
 * Response shapes of the Urban ATC FastAPI server (backend/app/schemas), limited to the fields
 * the console reads. Keep in step with the backend when it changes.
 */

import type { CityReference } from './cityBlueprint';

export type DepartmentCode = 'WATER' | 'ROADS_TRAFFIC' | 'ELECTRICITY' | 'WASTE_MANAGEMENT';
export type RoleCode = 'FIELD_WORKER' | 'DEPARTMENT_ADMIN' | 'CENTRAL_ADMIN';
export type AccessScope = 'CITY' | 'DEPARTMENT' | 'OWN';

export type Permission =
  | 'profile:read'
  | 'incident:submit'
  | 'planned_work:submit'
  | 'submission:read_own'
  | 'task:read_assigned'
  | 'task:update_progress'
  | 'evidence:upload'
  | 'department_records:read'
  | 'submission:review'
  | 'report:verify'
  | 'action_plan:review'
  | 'action_plan:decide'
  | 'task:assign'
  | 'department_operations:monitor'
  | 'city_operations:read'
  | 'cross_department:review'
  | 'department:administer'
  | 'user:manage'
  | 'city_approval:manage';

export interface DepartmentRef {
  id: string;
  code: DepartmentCode;
  name: string;
}

/** GET /users/me */
export interface UserProfile {
  id: string;
  employee_id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  role: { code: RoleCode; name: string };
  department: DepartmentRef | null;
  account_status: 'ACTIVE' | 'INACTIVE';
}

/** GET /auth/permissions */
export interface PermissionsResponse {
  role: RoleCode;
  scope: AccessScope;
  department_id: string | null;
  permissions: Permission[];
}

export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT';
export type PriorityLevel = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

export type IncidentStatus =
  | 'REPORTED'
  | 'UNDER_REVIEW'
  | 'VERIFIED'
  | 'ANALYZING'
  | 'PLAN_PENDING'
  | 'APPROVED'
  | 'IN_PROGRESS'
  | 'RESOLVED'
  | 'REJECTED'
  | 'CLOSED';

export type PlannedWorkStatus =
  | 'PENDING'
  | 'UNDER_REVIEW'
  | 'MODIFICATION_REQUESTED'
  | 'APPROVED'
  | 'REJECTED'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'CANCELLED';

export type IncidentLifecycle = 'PENDING' | 'ACTIVE' | 'UNRESOLVED' | 'CLOSED' | 'ALL';

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type IncidentSituation = 'ESCALATING' | 'ONGOING' | 'CONTAINED' | 'RESOLVED';

/** A photo reference attached to a submission. Upload is a later server phase: `file_url` may
 * be a link the browser cannot open (a device path), so only http(s) URLs are shown as images. */
export interface Evidence {
  id: string;
  file_url: string;
  file_type: string;
  file_size: number;
  captured_at: string | null;
  uploaded_at: string;
}

/** IncidentOut */
export interface Incident {
  id: string;
  incident_number: string;
  title: string;
  incident_type: string;
  department: DepartmentRef;
  status: IncidentStatus;
  severity: Severity;
  priority: Priority;
  location_description: string | null;
  reported_at: string;
  updated_at: string;
  /** Phase 2 fields. Optional so the Phase 1 demo records stay valid. */
  description?: string;
  /** The reporting worker's user ID. The server has no endpoint to look up another user. */
  reported_by?: string | null;
  situation?: IncidentSituation | null;
  latitude?: number;
  longitude?: number;
  resolved_at?: string | null;
  evidence?: Evidence[];
  /** City Blueprint location (set when the reporter picked the point on the city map). */
  location_source?: 'CITY_BLUEPRINT' | 'GPS' | null;
  city_district_id?: string | null;
  city_feature_ids?: string[];
  city_reference?: CityReference | null;
}

export type CoordinationRequirement =
  | 'ROAD_CLOSURE'
  | 'TRAFFIC_DIVERSION'
  | 'POWER_SHUTDOWN'
  | 'WATER_INTERRUPTION'
  | 'WASTE_COLLECTION_CHANGE'
  | 'HEAVY_MACHINERY';

/** PlannedWorkOut */
export interface PlannedWork {
  id: string;
  work_number: string;
  title: string;
  work_type: string;
  department: DepartmentRef;
  status: PlannedWorkStatus;
  location_description: string;
  planned_start: string;
  planned_end: string;
  created_at: string;
  updated_at: string;
  description?: string;
  submitted_by?: string;
  coordination_requirements?: CoordinationRequirement[];
  notes?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  evidence?: Evidence[];
}

interface Counts {
  total: number;
  active: number;
}

/** GET /urban-state/overview */
export interface UrbanStateOverview {
  generated_at: string;
  scope: AccessScope;
  incidents: Counts & { by_status: Partial<Record<IncidentStatus, number>> };
  planned_work: Counts & { by_status: Partial<Record<PlannedWorkStatus, number>> };
  infrastructure: { total: number; simulated: number };
  departments: {
    department: DepartmentRef;
    incidents: Counts;
    planned_work: Counts;
    infrastructure_assets: number;
  }[];
  notes: string[];
}

/** PrioritisedIncident (one entry of a prioritisation run) */
export interface PrioritisedIncident {
  rank: number;
  incident: {
    incident_id: string;
    incident_number: string;
    title: string;
    department: DepartmentCode;
    status: IncidentStatus;
    severity: Severity;
    reported_at: string;
  };
  priority_level: PriorityLevel;
  score: number;
  needs_assessment: boolean;
  ranking_reason: string;
}

/** GET /decision-agent/prioritisations/latest */
export interface PrioritisationRun {
  run_id: string;
  generated_at: string;
  incident_count: number;
  level_counts: Partial<Record<PriorityLevel, number>>;
  items: PrioritisedIncident[];
  total: number;
}

/** GET /health/ready (no sign-in needed) */
export interface ReadinessResponse {
  status: 'ready' | 'not_ready';
  checks: { database: 'ok' | 'unavailable' | 'not_configured' };
}

// ------------------------------------------------------------------ tasks (GET /tasks …)

export type TaskStatus = 'ASSIGNED' | 'ACCEPTED' | 'IN_PROGRESS' | 'BLOCKED' | 'COMPLETED' | 'CANCELLED';
export type TaskPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT';
export type TaskUpdateType = 'PROGRESS' | 'OBSTACLE' | 'ASSISTANCE_REQUEST' | 'STATUS_CHANGE' | 'NOTE';

export interface PersonRef {
  id: string;
  full_name: string;
  employee_id: string;
}

export interface FieldTask {
  id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  progress: number;
  department: DepartmentCode;
  assignee: PersonRef;
  action_plan_id: string | null;
  plan_number: string | null;
  plan_action_id: string | null;
  subject_reference: string | null;
  latitude: number | null;
  longitude: number | null;
  location_description: string | null;
  due_at: string | null;
  assigned_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
  last_update: string | null;
}

export interface TaskUpdate {
  id: string;
  update_type: TaskUpdateType;
  note: string;
  progress: number | null;
  detail: string | null;
  author: PersonRef;
  created_at: string;
}

export interface FieldWorker {
  id: string;
  full_name: string;
  employee_id: string;
  department: DepartmentCode;
  open_tasks: number;
}
