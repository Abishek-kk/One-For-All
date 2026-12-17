import { Droplets, TrafficCone, Trash2, Zap, type LucideIcon } from 'lucide-react';

import type { DepartmentCode } from '@/api/types';

export const DEPARTMENT_ICONS: Record<DepartmentCode, LucideIcon> = {
  WATER: Droplets,
  ROADS_TRAFFIC: TrafficCone,
  ELECTRICITY: Zap,
  WASTE_MANAGEMENT: Trash2,
};

/** Same names and icons as the mobile app (CityServicesMobile/constants/departments.ts). */
export const DEPARTMENTS: { code: DepartmentCode; name: string; icon: LucideIcon }[] = [
  { code: 'WATER', name: 'Water Management', icon: Droplets },
  { code: 'ROADS_TRAFFIC', name: 'Roads & Traffic', icon: TrafficCone },
  { code: 'ELECTRICITY', name: 'Electricity', icon: Zap },
  { code: 'WASTE_MANAGEMENT', name: 'Waste Management', icon: Trash2 },
];

export const departmentName = (code: DepartmentCode) => DEPARTMENTS.find((d) => d.code === code)?.name ?? code;
