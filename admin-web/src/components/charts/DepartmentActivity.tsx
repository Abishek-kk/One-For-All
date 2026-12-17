import type { UrbanStateOverview } from '@/api/types';
import { DepartmentIcon } from '@/components/ui/DepartmentIcon';
import { count, formatNumber } from '@/lib/format';

import { ChartTooltip, Legend } from './ChartParts';
import { useChartTooltip } from './useChartTooltip';

const SERIES = [
  { key: 'incidents', label: 'Open incidents', color: 'var(--color-series-1)' },
  { key: 'works', label: 'Active planned work', color: 'var(--color-series-3)' },
] as const;

type DepartmentRow = UrbanStateOverview['departments'][number] & { inScope: boolean };

/** Open incidents and active planned work per department, on one shared scale. */
export function DepartmentActivity({ rows, table }: { rows: DepartmentRow[]; table: boolean }) {
  const { tooltip, bind } = useChartTooltip();
  const max = Math.max(1, ...rows.flatMap((r) => [r.incidents.active, r.planned_work.active]));

  if (table) {
    return (
      <table className="w-full text-sm">
        <caption className="sr-only">Activity by department</caption>
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th scope="col" className="py-2 font-medium">Department</th>
            <th scope="col" className="py-2 text-right font-medium">Open incidents</th>
            <th scope="col" className="py-2 text-right font-medium">All incidents</th>
            <th scope="col" className="py-2 text-right font-medium">Active planned work</th>
            <th scope="col" className="py-2 text-right font-medium">All planned work</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={row.department.id} className={row.inScope ? '' : 'text-slate-400'}>
              <th scope="row" className="py-2 text-left font-medium text-slate-700">
                {row.department.name}
                {row.inScope ? null : <span className="ml-1 text-xs font-normal text-slate-400">(outside your access)</span>}
              </th>
              <td className="py-2 text-right tabular-nums">{row.inScope ? formatNumber(row.incidents.active) : '—'}</td>
              <td className="py-2 text-right tabular-nums">{row.inScope ? formatNumber(row.incidents.total) : '—'}</td>
              <td className="py-2 text-right tabular-nums">{row.inScope ? formatNumber(row.planned_work.active) : '—'}</td>
              <td className="py-2 text-right tabular-nums">{row.inScope ? formatNumber(row.planned_work.total) : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  return (
    <div data-chart className="relative">
      <Legend items={SERIES.map(({ label, color }) => ({ label, color }))} />
      <ul className="mt-4 space-y-4">
        {rows.map((row) => {
          const values = { incidents: row.incidents.active, works: row.planned_work.active };
          return (
            <li key={row.department.id} className={row.inScope ? '' : 'opacity-60'}>
              <div className="mb-1.5 flex items-center justify-between gap-2 text-xs">
                <span className="flex items-center gap-2 font-medium text-slate-800">
                  <DepartmentIcon code={row.department.code} className="size-3.5 text-slate-500" />
                  {row.department.name}
                </span>
                <span className="text-slate-500">
                  {row.inScope
                    ? `${count(row.incidents.total, 'incident')} · ${count(row.planned_work.total, 'planned work')} in total`
                    : 'Outside your access'}
                </span>
              </div>
              {row.inScope ? (
                <div className="space-y-1">
                  {SERIES.map((series) => {
                    const value = values[series.key];
                    return (
                      <div key={series.key} className="flex items-center gap-2">
                        <div className="h-3 flex-1">
                          <div
                            {...bind(
                              <>
                                {row.department.name} · <span className="font-medium">{series.label}</span>: {formatNumber(value)}
                              </>,
                            )}
                            aria-label={`${row.department.name}, ${series.label}: ${value}`}
                            className="h-3 rounded-r outline-offset-1"
                            style={{ width: value === 0 ? '2px' : `${(value / max) * 100}%`, background: value === 0 ? '#cbd5e1' : series.color }}
                          />
                        </div>
                        <span className="w-8 text-right text-xs tabular-nums text-slate-700">{formatNumber(value)}</span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="h-3 rounded bg-slate-100" aria-hidden />
              )}
            </li>
          );
        })}
      </ul>
      <ChartTooltip tooltip={tooltip} />
    </div>
  );
}
