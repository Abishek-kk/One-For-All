import { useState } from 'react';

export interface ExportAction {
  label: string;
  run: () => Promise<void> | void;
}

export function ExportMenu({ actions }: { actions: ExportAction[] }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  return (
    <div className="relative" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}>
      <button className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50" onClick={() => setOpen((o) => !o)} data-testid="export-button">
        {busy ? 'Exporting…' : 'Export ▾'}
      </button>
      {open && (
        <ul className="absolute right-0 top-full z-[1500] mt-1 w-72 rounded border border-slate-200 bg-white py-1 shadow-lg">
          {actions.map((a) => (
            <li key={a.label}>
              <button
                className="block w-full px-3 py-1.5 text-left text-sm hover:bg-cyan-50"
                onClick={async () => {
                  setOpen(false);
                  setBusy(a.label);
                  try { await a.run(); } finally { setBusy(null); }
                }}
              >
                {a.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
