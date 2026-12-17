import { Droplets, TrafficCone, Trash2, Zap, type LucideIcon } from 'lucide-react-native';

import type { Department } from '@/types/department';

export const departments: Department[] = [
  'Water Management',
  'Roads & Traffic',
  'Electricity',
  'Waste Management',
];

export const departmentIcons: Record<Department, LucideIcon> = {
  'Water Management': Droplets,
  'Roads & Traffic': TrafficCone,
  Electricity: Zap,
  'Waste Management': Trash2,
};

/** Employee ID prefix for each department (e.g. WM-10482). */
export const departmentPrefixes: Record<Department, string> = {
  'Water Management': 'WM',
  'Roads & Traffic': 'RT',
  Electricity: 'EL',
  'Waste Management': 'SW',
};
