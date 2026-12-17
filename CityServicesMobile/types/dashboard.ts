export type WorkStatus = 'pending' | 'approved' | 'in_progress' | 'completed';

export type Department =
  'Water Management' | 'Roads & Traffic' | 'Electricity' | 'Waste Management';

export interface TechnicianProfile {
  name: string;
  employeeId: string;
  department: Department;
}

export type WorkSummaryCounts = Record<WorkStatus, number>;

export interface ActivityItem {
  id: string;
  title: string;
  description: string;
  /** ISO 8601 timestamp. */
  timestamp: string;
  status: WorkStatus;
}
