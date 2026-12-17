import { Droplets } from 'lucide-react';

import type { DepartmentCode } from '@/api/types';
import { DEPARTMENT_ICONS } from '@/lib/departments';

export function DepartmentIcon({ code, className }: { code: DepartmentCode; className?: string }) {
  const Icon = DEPARTMENT_ICONS[code] ?? Droplets;
  return <Icon className={className} aria-hidden />;
}
