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
  { path: '/records', label: 'All Records', icon: FileStack, permission: 'department_records:read' },
  { path: '/ai-priority', label: 'AI Priority Management', icon: ListOrdered, permission: 'submission:review' },
  { path: '/ai-recommendations', label: 'AI Recommendations', icon: BrainCircuit, permission: 'action_plan:review' },
  // The server lets department administrators read coordination for their own department.
  { path: '/coordination', label: 'Cross-Department Coordination', icon: GitMerge, permission: 'submission:review' },
  { path: '/tasks', label: 'Task Management', icon: ClipboardList, permission: 'task:assign' },
  { path: '/map', label: 'Infrastructure Map', icon: Map },
  // Built from the per-record histories, which every reviewing administrator may read.
  { path: '/audit-logs', label: 'Audit Logs', icon: ScrollText, permission: 'submission:review' },
  {
    path: '/settings',
    label: 'Settings',
    icon: Settings,
    summary: 'Your profile, session and console preferences.',
    backend: { available: ['GET /users/me', 'GET /auth/permissions'], missing: ['User and department management endpoints'] },
  },
];
