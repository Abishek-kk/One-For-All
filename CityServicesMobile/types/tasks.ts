import type { WorkStatus } from './dashboard';
import type { Department } from './department';
import type { Severity } from './reports';

export interface SiteLocation {
  label: string;
  address: string;
  /** Coordinates of the work site (from the work order, not device GPS); null when not recorded. */
  latitude: number | null;
  longitude: number | null;
}

export type TaskUpdateType = 'started' | 'progress' | 'obstacle' | 'assistance' | 'completed';

export type ObstacleType =
  | 'utility_conflict'
  | 'access_blocked'
  | 'unsafe_conditions'
  | 'equipment_failure'
  | 'material_shortage'
  | 'other';

export type AssistanceType =
  'crew' | 'equipment' | 'supervisor' | 'other_department' | 'traffic_police';

export interface TaskUpdate {
  id: string;
  type: TaskUpdateType;
  note: string;
  /** 0–100, recorded for progress and completion updates. */
  progress: number | null;
  /** Obstacle or assistance type label, when relevant. */
  detail: string | null;
  photoUris: string[];
  /** ISO 8601. */
  createdAt: string;
}

export interface Task {
  id: string;
  title: string;
  summary: string;
  department: Department;
  assigneeId: string;
  status: WorkStatus;
  priority: Severity;
  location: SiteLocation;
  instructions: string[];
  /** ISO 8601. */
  dueAt: string;
  planId: string | null;
  progress: number;
  updates: TaskUpdate[];
  openObstacle: boolean;
  assistanceRequested: boolean;
  /** ISO 8601. */
  assignedAt: string;
}

export interface TaskUpdateInput {
  type: Exclude<TaskUpdateType, 'started'>;
  note: string;
  progress: number | null;
  detail: string | null;
  photoUris: string[];
}
