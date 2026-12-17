import {
  BrainCircuit,
  ClipboardList,
  FileStack,
  GitMerge,
  LayoutDashboard,
  ListOrdered,
  Map,
  ScrollText,
  Settings,
  type LucideIcon,
} from 'lucide-react';

import type { Permission } from '@/api/types';

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  /** Server permission needed (backend/app/core/security.py). Hidden behind a lock without it. */
  permission?: Permission;
  /** Placeholder pages: what the page will do, and what the server offers for it today. */
  summary?: string;
  backend?: { available: string[]; missing: string[] };
}

export const NAV_ITEMS: NavItem[] = [
  { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  {
    path: '/records',
    label: 'All Records',
    icon: FileStack,
    permission: 'department_records:read',
    summary: 'Search, filter and open every incident and planned-work record in your scope.',
    backend: {
      available: ['GET /incidents', 'GET /planned-works', 'GET /urban-state/entities', 'PATCH /incidents/{id}/status', 'PATCH /planned-works/{id}/status'],
      missing: [],
    },
  },
  {
    path: '/ai-priority',
    label: 'AI Priority Management',
    icon: ListOrdered,
    permission: 'submission:review',
    summary: 'Run and review the central agent’s ranking of open incidents, with its factors and reasoning.',
    backend: {
      available: ['POST /decision-agent/prioritisations', 'GET /decision-agent/prioritisations', 'GET /decision-agent/prioritisations/latest'],
      missing: [],
    },
  },
  {
    path: '/ai-recommendations',
    label: 'AI Recommendations',
    icon: BrainCircuit,
    permission: 'action_plan:review',
    summary: 'Incident analyses and coordinated decisions from the central agent, for administrator review.',
    backend: {
      available: ['GET /intelligence/analyses/recent', 'POST /intelligence/analyses/{id}/review', 'GET /decision-agent/incidents/{id}/decisions'],
      missing: [],
    },
  },
  {
    path: '/coordination',
    label: 'Cross-Department Coordination',
    icon: GitMerge,
    permission: 'cross_department:review',
    summary: 'Conflicts between departments’ planned work and incidents, and preflight checks before approval.',
    backend: {
      available: ['POST /decision-agent/planned-works/{id}/analyze', 'GET /dependency-graph/{id}'],
      missing: [],
    },
  },
  {
    path: '/tasks',
    label: 'Task Management',
    icon: ClipboardList,
    permission: 'task:assign',
    summary: 'Assign field tasks and follow their progress updates.',
    backend: { available: [], missing: ['Task list, assignment and progress-update endpoints (the tasks table exists; no API yet)'] },
  },
  {
    path: '/map',
    label: 'Infrastructure Map',
    icon: Map,
    summary: 'Infrastructure assets, incidents and nearby public places on a city map.',
    backend: { available: ['GET /gis/infrastructure', 'GET /gis/incidents', 'GET /gis/nearby-places'], missing: [] },
  },
  {
    path: '/audit-logs',
    label: 'Audit Logs',
    icon: ScrollText,
    permission: 'city_operations:read',
    summary: 'Who changed what and when, across every department.',
    backend: { available: [], missing: ['An audit-log read endpoint (the audit_logs table is written to; no API reads it yet)'] },
  },
  {
    path: '/settings',
    label: 'Settings',
    icon: Settings,
    summary: 'Your profile, session and console preferences.',
    backend: { available: ['GET /users/me', 'GET /auth/permissions'], missing: ['User and department management endpoints'] },
  },
];
