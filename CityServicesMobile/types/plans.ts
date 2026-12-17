import type { Department } from './department';

export type PlanStatus =
  'awaiting_approval' | 'approved' | 'rejected' | 'modified' | 'under_execution' | 'completed';

export interface PlanAction {
  department: Department;
  description: string;
}

export interface PlanStep {
  order: number;
  department: Department;
  title: string;
  /** ISO 8601. */
  startsAt: string;
  endsAt: string;
}

export interface PlanStatusChange {
  status: PlanStatus;
  /** ISO 8601. */
  at: string;
  note: string;
}

/** Full plan as held by the controller. Never sent to the device unfiltered. */
export interface ActionPlan {
  id: string;
  title: string;
  incidentId: string;
  incidentTitle: string;
  analysisId: string | null;
  status: PlanStatus;
  history: PlanStatusChange[];
  departments: Department[];
  actions: PlanAction[];
  sequence: PlanStep[];
  /** ISO 8601. */
  scheduleStart: string;
  scheduleEnd: string;
  alternatives: string[];
  safety: string[];
  /** ISO 8601. */
  generatedAt: string;
  version: number;
}

/**
 * What a technician may see: their department's actions in full, other
 * departments' steps only as a redacted placeholder.
 */
export interface PlanStepView {
  order: number;
  department: Department;
  title: string | null;
  startsAt: string;
  endsAt: string;
  isOwnDepartment: boolean;
}

export interface TechnicianPlanView extends Omit<ActionPlan, 'actions' | 'sequence'> {
  ownActions: PlanAction[];
  sequence: PlanStepView[];
  acknowledged: boolean;
  relatedTaskIds: string[];
}
