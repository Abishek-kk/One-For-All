import type { ColorToken } from '@/constants/colors';
import type { WorkStatus } from '@/types/dashboard';

interface WorkStatusAppearance {
  label: string;
  color: ColorToken;
  subtleColor: ColorToken;
}

/** Single source of truth for how each work status is labelled and coloured. */
export const workStatusAppearance: Record<WorkStatus, WorkStatusAppearance> = {
  pending: { label: 'Pending', color: 'warning', subtleColor: 'warningSubtle' },
  approved: { label: 'Approved', color: 'primary', subtleColor: 'primarySubtle' },
  in_progress: { label: 'In Progress', color: 'secondary', subtleColor: 'secondarySubtle' },
  completed: { label: 'Completed', color: 'success', subtleColor: 'successSubtle' },
};

export const workStatusOrder: WorkStatus[] = ['pending', 'approved', 'in_progress', 'completed'];
