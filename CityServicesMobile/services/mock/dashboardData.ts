/**
 * TEMPORARY mock data for the Home dashboard.
 * Replace with real data sources when the backend is introduced.
 */
import type { ActivityItem, TechnicianProfile, WorkSummaryCounts } from '@/types/dashboard';

const HOUR_MS = 60 * 60 * 1000;
const hoursAgo = (hours: number) => new Date(Date.now() - hours * HOUR_MS).toISOString();

export const mockTechnician: TechnicianProfile = {
  name: 'Abishek Kumar',
  employeeId: 'WM-10482',
  department: 'Water Management',
};

export const mockWorkSummary: WorkSummaryCounts = {
  pending: 4,
  approved: 3,
  in_progress: 2,
  completed: 18,
};

export const mockUnreadNotificationCount = 3;

export const mockRecentActivity: ActivityItem[] = [
  {
    id: 'act-1',
    title: 'Pipeline leak repaired',
    description: 'Main supply line, Market Road, Sector 12',
    timestamp: hoursAgo(2),
    status: 'completed',
  },
  {
    id: 'act-2',
    title: 'Valve inspection started',
    description: 'Pump Station 3, Lakeview',
    timestamp: hoursAgo(5),
    status: 'in_progress',
  },
  {
    id: 'act-3',
    title: 'Meter replacement approved',
    description: 'Residential Block C, Green Park',
    timestamp: hoursAgo(26),
    status: 'approved',
  },
  {
    id: 'act-4',
    title: 'Low pressure complaint',
    description: 'Awaiting supervisor review, Ward 8',
    timestamp: hoursAgo(50),
    status: 'pending',
  },
];
