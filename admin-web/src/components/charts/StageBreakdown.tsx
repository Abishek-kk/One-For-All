import { formatNumber } from '@/lib/format';

import { ChartTooltip, Legend } from './ChartParts';
import { useChartTooltip } from './useChartTooltip';

export interface StageRow {
  label: string;
  values: { key: string; label: string; value: number }[];
}

const COLORS: Record<string, string> = {
  pending: 'var(--color-series-2)',
  active: 'var(--color-series-1)',
  closed: 'var(--color-series-3)',
};

/** One 100% stacked bar per record type: how its records split across lifecycle stages. */
export function StageBreakdown({ rows, table }: { rows: StageRow[]; table: boolean }) {
  const { tooltip, bind } = useChartTooltip();
  const stages = rows[0]?.values ?? [];

  if (table) {
    return (
      <table className="w-full text-sm">
        <caption className="sr-only">Records by lifecycle stage</caption>
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th scope="col" className="py-2 font-medium">Record type</th>
            {stages.map((stage) => (
              <th key={stage.key} scope="col" className="py-2 text-right font-medium">{stage.label}</th>
            ))}
            <th scope="col" className="py-2 text-right font-medium">Total</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="py-2 text-left font-medium text-slate-700">{row.label}</th>
              {row.values.map((value) => (
                <td key={value.key} className="py-2 text-right tabular-nums text-slate-700">{formatNumber(value.value)}</td>
              ))}
              <td className="py-2 text-right font-medium tabular-nums text-slate-900">
                {formatNumber(row.values.reduce((sum, v) => sum + v.value, 0))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  return (
    <div data-chart className="relative space-y-4">
      <Legend items={stages.map((stage) => ({ label: stage.label, color: COLORS[stage.key] ?? '#94a3b8' }))} />
      {rows.map((row) => {
        const total = row.values.reduce((sum, v) => sum + v.value, 0);
        return (
          <div key={row.label}>
            <div className="mb-1.5 flex items-baseline justify-between text-xs">
              <span className="font-medium text-slate-700">{row.label}</span>
              <span className="tabular-nums text-slate-500">{formatNumber(total)} total</span>
            </div>
            {total === 0 ? (
              <div className="flex h-7 items-center rounded bg-slate-100 px-2 text-xs text-slate-500">No records</div>
            ) : (
              <div className="flex h-7 gap-0.5" role="img" aria-label={`${row.label}: ${row.values.map((v) => `${v.label} ${v.value}`).join(', ')}`}>
                {row.values
                  .filter((v) => v.value > 0)
                  .map((v, index, shown) => {
                    const share = v.value / total;
                    return (
                      <div
                        key={v.key}
                        {...bind(
                          <>
                            <span className="font-medium">{v.label}</span> · {formatNumber(v.value)} ({Math.round(share * 100)}%)
                          </>,
                        )}
                        className={`flex min-w-1 items-center justify-center text-xs font-medium text-slate-950 outline-offset-1 ${index === 0 ? 'rounded-l' : ''} ${index === shown.length - 1 ? 'rounded-r' : ''}`}
                        style={{ width: `${share * 100}%`, background: COLORS[v.key] }}
                      >
                        {share >= 0.08 ? <span className="tabular-nums">{formatNumber(v.value)}</span> : null}
                      </div>
                    );
                  })}
              </div>
            )}
          </div>
        );
      })}
      <ChartTooltip tooltip={tooltip} />
    </div>
  );
}
