/** Shows the validation result of an imported file; only a file without errors can be added. */
import type { ImportCheck } from '../../services/importService';
import { Modal } from '../layout/Modal';

export function ImportDialog({ check, onAdd, onClose, storeError }: { check: ImportCheck; onAdd: () => void; onClose: () => void; storeError: string | null }) {
  const errors = check.report?.issues.filter((i) => i.severity === 'error') ?? [];
  const warnings = check.report?.issues.filter((i) => i.severity === 'warning') ?? [];
  const ok = !check.parseError && check.report && errors.length === 0 && (check.data?.features?.length ?? 0) > 0;
  return (
    <Modal title={`Import ${check.fileName}`} onClose={onClose}>
      <div className="space-y-3 text-sm" data-testid="import-dialog">
        {check.parseError && <p className="rounded bg-red-50 p-2 text-red-800">{check.parseError}</p>}
        {check.report && (
          <p className={`rounded p-2 ${ok ? 'bg-emerald-50 text-emerald-900' : 'bg-red-50 text-red-900'}`}>
            {check.report.totals.features} features checked: {errors.length} errors, {warnings.length} warnings.{' '}
            {ok ? 'The file can be added to the map.' : 'Fix the errors and import the file again; it has not been added.'}
          </p>
        )}
        {[...errors, ...warnings].length > 0 && (
          <ul className="max-h-60 space-y-1 overflow-y-auto text-[12px]">
            {[...errors, ...warnings].slice(0, 200).map((i, k) => (
              <li key={k}><span className={i.severity === 'error' ? 'text-red-700' : 'text-amber-700'}>[{i.severity}]</span> {i.featureId ?? ''} {i.message}</li>
            ))}
          </ul>
        )}
        <p className="text-xs text-slate-500">
          Imported features must be valid GeoJSON in WGS 84, have an id, feature_type, name, district_id and data_source, use IDs not already in the
          dataset, and lie inside the city boundary. Accepted imports are kept in this browser only.
        </p>
        {storeError && <p className="text-red-700">{storeError}</p>}
        <div className="flex justify-end gap-2">
          <button className="rounded border border-slate-300 px-3 py-1.5" onClick={onClose}>Cancel</button>
          <button className="rounded bg-cyan-600 px-3 py-1.5 text-white disabled:opacity-40" disabled={!ok} onClick={onAdd}>Add to map</button>
        </div>
      </div>
    </Modal>
  );
}
