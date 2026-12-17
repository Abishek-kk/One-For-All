import { useState } from 'react';

import type { EscalationOut } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import type { PriorityLevel } from '@/api/types';
import { Dialog, Field } from '@/components/ui/Dialog';
import { inputClass, MIN_REASON, reasonHint } from '@/lib/forms';
import { Notice } from '@/components/ui/Page';
import { useServerAction } from '@/data/live';
import { SEVERITY_LABEL } from '@/lib/status';

const LEVELS: PriorityLevel[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
const RANK: Record<PriorityLevel, number> = { CRITICAL: 4, HIGH: 3, MEDIUM: 2, LOW: 1 };

/**
 * Override an incident's priority (POST /decision-agent/incidents/{id}/priority-override). The
 * server enforces who may (own department, never one's own submission) and refuses lowering
 * below High while an emergency escalation is open; its answer is shown as is.
 */
export function OverrideDialog({
  open,
  onClose,
  incidentId,
  reference,
  computed,
  current,
}: {
  open: boolean;
  onClose: () => void;
  incidentId: string;
  reference: string;
  computed: PriorityLevel;
  current: PriorityLevel;
}) {
  const [level, setLevel] = useState<PriorityLevel>(current);
  const [reason, setReason] = useState('');
  const action = useServerAction((args: { level: PriorityLevel; reason: string }) => serverApi.overridePriority(incidentId, args.level, args.reason.trim()));
  const close = () => {
    setReason('');
    action.reset();
    onClose();
  };
  const lowering = RANK[level] < RANK[computed];

  return (
    <Dialog
      open={open}
      onClose={close}
      title={`Override priority of ${reference}`}
      description={`The central agent computed ${SEVERITY_LABEL[computed]}. Your override ranks the incident in later prioritisations; the computed level stays on record.`}
      submitLabel="Confirm override"
      submitDisabled={reason.trim().length < MIN_REASON || level === current}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate({ level, reason }, { onSuccess: close })}
    >
      <Field label="New priority level" htmlFor="override-level">
        <select id="override-level" className={inputClass} value={level} onChange={(e) => setLevel(e.target.value as PriorityLevel)}>
          {LEVELS.map((l) => (
            <option key={l} value={l}>
              {SEVERITY_LABEL[l]}
              {l === computed ? ' (computed by the agent)' : ''}
            </option>
          ))}
        </select>
      </Field>
      {lowering ? (
        <Notice tone="warning" title="Lowering below the computed level">
          A lower priority changes the order of work only. It does not mean the incident is safe to delay, and it never closes an
          escalation: open emergencies stay on the escalation list until acknowledged.
        </Notice>
      ) : null}
      <Field label="Reason for the override" htmlFor="override-reason" hint={reasonHint(reason)}>
        <textarea id="override-reason" rows={3} maxLength={1000} className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} required />
      </Field>
    </Dialog>
  );
}

export function ClearOverrideDialog({ open, onClose, incidentId, reference }: { open: boolean; onClose: () => void; incidentId: string; reference: string }) {
  const [reason, setReason] = useState('');
  const action = useServerAction((text: string) => serverApi.clearPriorityOverride(incidentId, text.trim()));
  const close = () => {
    setReason('');
    action.reset();
    onClose();
  };
  return (
    <Dialog
      open={open}
      onClose={close}
      title={`Remove the priority override of ${reference}`}
      description="The computed level ranks the incident again from the next prioritisation."
      submitLabel="Remove override"
      submitDisabled={reason.trim().length < MIN_REASON}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(reason, { onSuccess: close })}
    >
      <Field label="Reason" htmlFor="clear-reason" hint={reasonHint(reason)}>
        <textarea id="clear-reason" rows={3} maxLength={1000} className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Dialog>
  );
}

export function AcknowledgeDialog({ escalation, reference, onClose }: { escalation: EscalationOut | null; reference: string; onClose: () => void }) {
  const [note, setNote] = useState('');
  const action = useServerAction((text: string) => serverApi.acknowledgeEscalation(escalation!.escalation_id, text.trim()));
  const close = () => {
    setNote('');
    action.reset();
    onClose();
  };
  return (
    <Dialog
      open={escalation !== null}
      onClose={close}
      title={`Acknowledge the ${escalation?.level === 'EMERGENCY' ? 'emergency' : 'urgent'} escalation of ${reference}`}
      description="Records that an administrator has looked at the incident. It executes nothing and does not change the priority."
      submitLabel="Acknowledge"
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(note, { onSuccess: close })}
    >
      <Field label="Note (optional)" htmlFor="ack-note" hint="What was done or seen. Kept in the audit history.">
        <textarea id="ack-note" rows={3} maxLength={1000} className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
    </Dialog>
  );
}
