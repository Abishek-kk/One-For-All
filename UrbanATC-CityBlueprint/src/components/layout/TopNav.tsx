import { useRef, type ReactNode } from 'react';
import type { ValidationReport } from '../../core/validation';

interface Props {
  cityName: string;
  search: ReactNode;
  exportMenu: ReactNode;
  report: ValidationReport | null;
  onFitCity: () => void;
  onOpenValidation: () => void;
  onImportFile: (file: File) => void;
}

export function TopNav({ cityName, search, exportMenu, report, onFitCity, onOpenValidation, onImportFile }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  return (
    <header className="flex items-center gap-4 border-b border-slate-200 bg-white px-4 py-2 shadow-sm">
      <div className="shrink-0">
        <h1 className="text-[15px] font-bold leading-tight text-slate-900">Urban ATC — City Blueprint</h1>
        <div className="text-xs text-slate-500">
          {cityName} · <span className="font-semibold text-amber-700">simulated city</span>
        </div>
      </div>
      {search}
      <div className="flex shrink-0 items-center gap-2">
        <button className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50" onClick={onFitCity} data-testid="fit-city">Fit city</button>
        <button
          className={`rounded border px-3 py-1.5 text-sm ${!report ? 'border-slate-300 text-slate-500' : report.passed ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'border-red-300 bg-red-50 text-red-800'}`}
          onClick={onOpenValidation}
          data-testid="validation-button"
        >
          {!report ? 'Validating…' : report.passed ? `Valid ✓ ${report.totals.warnings ? `(${report.totals.warnings} warnings)` : ''}` : `${report.totals.errors} errors`}
        </button>
        <button className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50" onClick={() => fileRef.current?.click()}>Import</button>
        <input
          ref={fileRef}
          type="file"
          accept=".geojson,.json,application/geo+json,application/json"
          className="hidden"
          data-testid="import-input"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onImportFile(f);
            e.target.value = '';
          }}
        />
        {exportMenu}
      </div>
    </header>
  );
}
