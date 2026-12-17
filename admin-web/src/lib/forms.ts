/** Form helpers shared by the decision dialogs. */
export const inputClass =
  'block w-full rounded-md border-0 bg-white px-3 py-2 text-sm text-slate-900 ring-1 ring-inset ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-brand-600 focus:outline-none disabled:bg-slate-50 disabled:text-slate-500';

/** The server's minimum for a decision reason (PriorityOverrideRequest, DecisionRequest, ...). */
export const MIN_REASON = 10;

export function reasonHint(value: string, min = MIN_REASON) {
  const left = min - value.trim().length;
  return left > 0 ? `Required. At least ${min} characters (${left} more). Kept in the audit history.` : 'Kept in the audit history.';
}
