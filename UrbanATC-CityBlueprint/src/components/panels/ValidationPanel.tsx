/** Validation report of the loaded dataset (the same checks as `npm run validate`). */
import type { ValidationReport } from '../../core/validation';
import { downloadText } from '../../utils/download';
import { Modal } from '../layout/Modal';

export function ValidationPanel({ report, onClose, onSelect }: { report: ValidationReport | null; onClose: () => void; onSelect: (id: string) => void }) {
  return (
    <Modal title="Data validation report" onClose={onClose} wide>
      {!report ? (
        <p className="text-sm text-slate-500">Validating…</p>
      ) : (
        <div className="space-y-4 text-sm" data-testid="validation-report">
          <div className={`rounded p-3 ${report.passed ? 'bg-emerald-50 text-emerald-900' : 'bg-red-50 text-red-900'}`}>
            <strong>{report.passed ? 'Passed' : 'Failed'}</strong> — {report.totals.features.toLocaleString('en-IN')} features in {report.totals.layers} layers,{' '}
            {report.totals.errors} errors, {report.totals.warnings} warnings. Coordinate reference system: {report.crs}.
            <button className="ml-3 text-xs underline" onClick={() => downloadText(JSON.stringify(report, null, 2), 'validation-report.json')}>Download JSON</button>
          </div>
          <table className="w-full text-[13px]">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-1">#</th><th>Check</th><th>Result</th><th className="text-right">Errors</th><th className="text-right">Warnings</th></tr></thead>
            <tbody>
              {report.checks.map((c, i) => (
                <tr key={c.id} className="border-b border-slate-100">
                  <td className="py-1">{i + 1}</td><td>{c.title}</td>
                  <td className={c.passed ? 'text-emerald-700' : 'font-semibold text-red-700'}>{c.passed ? 'Pass' : 'Fail'}</td>
                  <td className="text-right tabular-nums">{c.errors}</td><td className="text-right tabular-nums">{c.warnings}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <table className="w-full text-[12px]">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-1">Layer</th><th className="text-right">Features</th><th className="text-right">Invalid</th><th className="text-right">Missing props</th>
                <th className="text-right">Broken refs</th><th className="text-right">Duplicate IDs</th><th className="text-right">Out of boundary</th><th className="text-right">Duplicates</th><th className="text-right">Topology</th>
              </tr>
            </thead>
            <tbody>
              {report.layers.map((l) => (
                <tr key={l.layerId} className="border-b border-slate-100 tabular-nums">
                  <td className="py-1 font-mono">{l.file}</td><td className="text-right">{l.featureCount}</td><td className="text-right">{l.invalidFeatures}</td>
                  <td className="text-right">{l.missingProperties}</td><td className="text-right">{l.brokenReferences}</td><td className="text-right">{l.duplicateIds}</td>
                  <td className="text-right">{l.outOfBoundary}</td><td className="text-right">{l.duplicateFeatures}</td><td className="text-right">{l.topologyErrors}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {report.issues.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">Issues</h3>
              <ul className="max-h-64 space-y-1 overflow-y-auto text-[12px]">
                {report.issues.slice(0, 300).map((i, k) => (
                  <li key={k}>
                    <span className={i.severity === 'error' ? 'text-red-700' : 'text-amber-700'}>[{i.severity}]</span> {i.layerId}{' '}
                    {i.featureId && <button className="font-mono text-cyan-700 hover:underline" onClick={() => onSelect(i.featureId!)}>{i.featureId}</button>}: {i.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-xs text-slate-500">The same checks run from the command line with <code>npm run validate</code>, which writes reports/validation-report.json and .md.</p>
        </div>
      )}
    </Modal>
  );
}
