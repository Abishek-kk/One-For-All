import type { DepartmentCode } from '@/api/types';
import { DepartmentIcon } from '@/components/ui/DepartmentIcon';
import { departmentName } from '@/lib/departments';

export function DepartmentLabel({ code }: { code: DepartmentCode }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs text-slate-600">
      <DepartmentIcon code={code} className="size-3.5 text-slate-400" />
      {departmentName(code)}
    </span>
  );
}

export function Reference({ value }: { value: string }) {
  return <span className="font-mono text-xs text-slate-500">{value}</span>;
}
