import { Check, PencilLine, X } from 'lucide-react';
import { useState } from 'react';

import type { ActionDepartment, ActionPriority, PlanActionEdit, PlanOut } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import { Button } from '@/components/ui/Button';
import { Dialog, Field } from '@/components/ui/Dialog';
import { useServerAction } from '@/data/live';
import { DEPARTMENTS } from '@/lib/departments';
import { inputClass } from '@/lib/forms';
import { actionDepartmentName } from '@/lib/labels';

const PRIORITIES: ActionPriority[] = ['IMMEDIATE', 'HIGH', 'MEDIUM', 'LOW'];
const OWNERS: ActionDepartment[] = [...DEPARTMENTS.map((d) => d.code), 'CENTRAL_COORDINATION'];

type Open = 'approve' | 'reject' | 'modify' | null;

/**
 * Accept, reject and modify for a plan awaiting approval. The server records who decided and
 * when, and checks the permission again: a plan with several departments needs a central
 * administrator.
 */
export function PlanDecisions({ plan, canDecide, isCentral }: { plan: PlanOut; canDecide: boolean; isCentral: boolean }) {
  const [open, setOpen] = useState<Open>(null);
  const awaiting = plan.status === 'PENDING_APPROVAL' || plan.status === 'MODIFICATION_REQUESTED';
  const crossDepartment = new Set(plan.participating_departments).size > 1;
  const allowed = canDecide && awaiting && (!crossDepartment || isCentral);
  const why = !canDecide
    ? 'Your role does not include deciding on plans.'
    : !awaiting
      ? 'Only a plan awaiting approval can be decided.'
      : crossDepartment && !isCentral
        ? 'This plan involves several departments: a central administrator decides on it.'
        : undefined;

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" disabled={!allowed} title={why} onClick={() => setOpen('approve')}>
          <Check className="size-4" aria-hidden /> Accept
        </Button>
        <Button disabled={!allowed} title={why} onClick={() => setOpen('reject')}>
          <X className="size-4" aria-hidden /> Reject
        </Button>
        <Button disabled={!allowed} title={why} onClick={() => setOpen('modify')}>
          <PencilLine className="size-4" aria-hidden /> Modify
        </Button>
      </div>
      {why && awaiting ? <p className="mt-2 text-xs text-slate-500">{why}</p> : null}
      {open === 'approve' ? <ApproveDialog plan={plan} onClose={() => setOpen(null)} /> : null}
      {open === 'reject' ? <RejectDialog plan={plan} onClose={() => setOpen(null)} /> : null}
      {open === 'modify' ? <ModifyDialog plan={plan} onClose={() => setOpen(null)} /> : null}
    </>
  );
}

function ApproveDialog({ plan, onClose }: { plan: PlanOut; onClose: () => void }) {
  const [comments, setComments] = useState('');
  const action = useServerAction(() => serverApi.approvePlan(plan.plan_id, comments.trim()));
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Approve ${plan.plan_number}`}
      description={`Version ${plan.version}. Your name and the time are recorded; the plan's actions can then be assigned as field tasks.`}
      submitLabel="Approve plan"
      pending={action.isPending}
      error={action.error}
      submitDisabled={!plan.plan.validation.valid}
      onSubmit={() => action.mutate(undefined, { onSuccess: onClose })}
    >
      <Field label="Comment" htmlFor="approve-comment" hint="Optional.">
        <textarea id="approve-comment" rows={3} className={inputClass} value={comments} onChange={(e) => setComments(e.target.value)} />
      </Field>
    </Dialog>
  );
}

function RejectDialog({ plan, onClose }: { plan: PlanOut; onClose: () => void }) {
  const [reason, setReason] = useState('');
  const action = useServerAction(() => serverApi.rejectPlan(plan.plan_id, reason.trim()));
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Reject ${plan.plan_number}`}
      description="The reason is recorded with your decision and sent to the participating departments."
      submitLabel="Reject plan"
      submitTone="danger"
      submitDisabled={reason.trim().length < 3}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(undefined, { onSuccess: onClose })}
    >
      <Field label="Reason" htmlFor="reject-reason" hint="Required.">
        <textarea id="reject-reason" rows={4} className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Dialog>
  );
}

interface Draft {
  description: string;
  department: ActionDepartment;
  priority: ActionPriority;
  instructions: string;
  remove: boolean;
}

function ModifyDialog({ plan, onClose }: { plan: PlanOut; onClose: () => void }) {
  const actions = plan.plan.actions;
  const [reason, setReason] = useState('');
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() =>
    Object.fromEntries(
      actions.map((a) => [
        a.action_id,
        { description: a.description, department: a.department, priority: a.priority, instructions: a.instructions ?? '', remove: false },
      ]),
    ),
  );
  const edits: PlanActionEdit[] = actions.flatMap((a) => {
    const d = drafts[a.action_id];
    if (d.remove) return [{ action_id: a.action_id, remove: true }];
    const edit: PlanActionEdit = { action_id: a.action_id };
    if (d.description.trim() !== a.description) edit.description = d.description.trim();
    if (d.department !== a.department) edit.department = d.department;
    if (d.priority !== a.priority) edit.priority = d.priority;
    if (d.instructions.trim() !== (a.instructions ?? '')) edit.instructions = d.instructions.trim();
    return Object.keys(edit).length > 1 ? [edit] : [];
  });
  const remaining = actions.filter((a) => !drafts[a.action_id].remove).length;
  const action = useServerAction(() => serverApi.modifyPlan(plan.plan_id, { reason: reason.trim(), actions: edits }));
  const set = (id: string, patch: Partial<Draft>) => setDrafts((current) => ({ ...current, [id]: { ...current[id], ...patch } }));

  return (
    <Dialog
      open
      onClose={onClose}
      title={`Modify ${plan.plan_number}`}
      description="Your changes become a new version. It is ordered, scheduled and validated like a generated plan, and then awaits approval again. Earlier versions are kept."
      submitLabel={`Save as version ${plan.version + 1}`}
      submitDisabled={edits.length === 0 || reason.trim().length < 3 || remaining === 0 || edits.some((e) => e.description === '')}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(undefined, { onSuccess: onClose })}
    >
      <div className="max-h-[55vh] space-y-3 overflow-y-auto pr-1">
        {actions.map((a) => {
          const d = drafts[a.action_id];
          return (
            <fieldset key={a.action_id} className={`rounded-md border p-3 ${d.remove ? 'border-red-200 bg-red-50/50' : 'border-slate-200'}`}>
              <legend className="px-1 text-xs font-semibold text-slate-700">
                {a.action_id} · step {a.sequence}
              </legend>
              <label className="mb-2 flex items-center gap-2 text-xs text-red-800">
                <input type="checkbox" checked={d.remove} onChange={(e) => set(a.action_id, { remove: e.target.checked })} /> Remove this action
              </label>
              {!d.remove ? (
                <div className="space-y-2">
                  <textarea
                    aria-label={`${a.action_id} description`}
                    rows={2}
                    className={inputClass}
                    value={d.description}
                    onChange={(e) => set(a.action_id, { description: e.target.value })}
                  />
                  <div className="grid gap-2 sm:grid-cols-2">
                    <select aria-label={`${a.action_id} responsible department`} className={inputClass} value={d.department} onChange={(e) => set(a.action_id, { department: e.target.value as ActionDepartment })}>
                      {OWNERS.map((o) => (
                        <option key={o} value={o}>
                          {actionDepartmentName(o)}
                        </option>
                      ))}
                    </select>
                    <select aria-label={`${a.action_id} priority`} className={inputClass} value={d.priority} onChange={(e) => set(a.action_id, { priority: e.target.value as ActionPriority })}>
                      {PRIORITIES.map((p) => (
                        <option key={p} value={p}>
                          {p.charAt(0) + p.slice(1).toLowerCase()}
                        </option>
                      ))}
                    </select>
                  </div>
                  <input
                    aria-label={`${a.action_id} instructions`}
                    className={inputClass}
                    placeholder="Instructions for the field team (optional)"
                    value={d.instructions}
                    onChange={(e) => set(a.action_id, { instructions: e.target.value })}
                  />
                </div>
              ) : null}
            </fieldset>
          );
        })}
      </div>
      <Field label="Reason for the change" htmlFor="modify-reason" hint="Required. Kept with the new version.">
        <textarea id="modify-reason" rows={2} className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <p className="text-xs text-slate-500">
        {edits.length} change(s){remaining === 0 ? ' · a plan needs at least one action' : ''}
      </p>
    </Dialog>
  );
}
