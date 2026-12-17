import type { AssistanceType, ObstacleType } from '@/types/tasks';

export const progressSteps = [25, 50, 75, 90] as const;

export const obstacleOptions: { value: ObstacleType; label: string }[] = [
  { value: 'utility_conflict', label: 'Conflict with another utility' },
  { value: 'access_blocked', label: 'Site access blocked' },
  { value: 'unsafe_conditions', label: 'Unsafe conditions' },
  { value: 'equipment_failure', label: 'Equipment failure' },
  { value: 'material_shortage', label: 'Material shortage' },
  { value: 'other', label: 'Other' },
];

export const assistanceOptions: { value: AssistanceType; label: string }[] = [
  { value: 'crew', label: 'Additional crew' },
  { value: 'equipment', label: 'Equipment or vehicle' },
  { value: 'supervisor', label: 'Supervisor on site' },
  { value: 'other_department', label: 'Another department' },
  { value: 'traffic_police', label: 'Traffic police' },
];

export const detailLabel = (value: string): string =>
  [...obstacleOptions, ...assistanceOptions].find((option) => option.value === value)?.label ??
  value;
