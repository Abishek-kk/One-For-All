import { CalendarClock, ChevronDown, ChevronRight, Radar } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import type { ConflictOut, ConflictResolution, ConflictStatus, CoordinationSummary } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import type { DepartmentCode } from '@/api/types';
import { useSession } from '@/auth/useAuth';
import { DepartmentImpactCards, FindingGroups } from '@/components/ai/AiBlocks';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { DepartmentIcon } from '@/components/ui/DepartmentIcon';
import { Dialog, Field } from '@/components/ui/Dialog';
import { inputClass, MIN_REASON, reasonHint } from '@/lib/forms';
import { Bullets, Notice, PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { PersonName } from '@/components/ui/PersonName';
import { useConflicts, useCoordination, useCoordinations, usePlan, usePlans, useServerAction } from '@/data/live';
import { DEPARTMENTS } from '@/lib/departments';
import { formatDateTime, humanize } from '@/lib/format';
import { CONFLICT_STATUS_TONE, FINDING_CLASS, PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE } from '@/lib/status';

const PAGE_SIZE = 15;

/** The incident's plan: departments' responsibilities and the schedule, labelled approved or not. */
function Responsibilities({ incidentId }: { incidentId: string }) {
  const plans = usePlans({ incident_id: incidentId, limit: 5 });
  const plan = plans.data?.items.find((p) => ['APPROVED', 'UNDER_EXECUTION', 'COMPLETED'].includes(p.status)) ?? plans.data?.items[0];
  if (plans.isPending) return <SkeletonRows rows={1} />;
  if (!plan) return <p className="text-xs text-slate-500">No action plan yet, so no department responsibilities or schedule have been set.</p>;
  return <PlanBlock planId={plan.plan_id} />;
}

function PlanBlock({ planId }: { planId: string }) {
  const query = usePlan(planId);
  if (query.isPending) return <SkeletonRows rows={1} />;
  if (query.isError) return <ErrorState error={query.error} compact />;
  const p = query.data;
  const approved = ['APPROVED', 'UNDER_EXECUTION', 'COMPLETED'].includes(p.status);
  const schedule = p.plan.proposed_schedule;
  return (
    <div className="space-y-2">
      <p className="flex flex-wrap items-center gap-2 text-xs">
        <Link to={`/ai-recommendations/${p.plan_id}`} className="font-medium text-brand-700 hover:underline">
          {p.plan_number}
        </Link>
        <Badge tone={PLAN_STATUS_TONE[p.status]}>{PLAN_STATUS_LABEL[p.status]}</Badge>
        <span className="flex items-center gap-1 text-slate-600">
          <CalendarClock className="size-3.5" aria-hidden />
          {approved ? 'Approved schedule' : 'Proposed schedule (not approved)'}:{' '}
          {schedule.respond_by ? `respond by ${formatDateTime(schedule.respond_by)}` : schedule.work_start ? `${formatDateTime(schedule.work_start)} – ${schedule.work_end ? formatDateTime(schedule.work_end) : 'open'}` : humanize(schedule.basis)}
        </span>
      </p>
      <ul className="grid gap-2 md:grid-cols-2">
        {p.plan.participating_departments.map((d) => (
          <li key={d.department} className="rounded-md border border-slate-200 p-2.5 text-xs">
            <p className="flex items-center justify-between gap-2">
              <DepartmentLabel code={d.department} />
              <Badge tone={d.role === 'PRIMARY' ? 'info' : 'neutral'}>{humanize(d.role)}</Badge>
            </p>
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-slate-700">
              {p.plan.actions
                .filter((a) => a.department === d.department)
                .map((a) => (
                  <li key={a.action_id}>
                    {a.description} <span className="text-slate-500">({humanize(a.schedule.timing).toLowerCase()})</span>
                  </li>
                ))}
            </ul>
          </li>
        ))}
      </ul>
      {p.plan.actions.some((a) => a.department === 'CENTRAL_COORDINATION') ? (
        <p className="text-xs text-slate-600">Central coordination: {p.plan.actions.filter((a) => a.department === 'CENTRAL_COORDINATION').map((a) => a.description).join(' · ')}</p>
      ) : null}
    </div>
  );
}

function CoordinationDetail({ incidentId }: { incidentId: string }) {
  const query = useCoordination(incidentId);
  if (query.isPending) return <SkeletonRows rows={3} />;
  if (query.isError) return <ErrorState error={query.error} compact />;
  if (!query.data) return <p className="text-sm text-slate-500">The analysis is no longer visible.</p>;
  return (
    <div className="space-y-4">
      <DepartmentImpactCards coordination={query.data} analysis={null} decision={null} />
      <FindingGroups coordination={query.data} />
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Department responsibilities and schedule</p>
        <Responsibilities incidentId={incidentId} />
      </div>
    </div>
  );
}

function CoordinationRow({ item }: { item: CoordinationSummary }) {
  const [open, setOpen] = useState(false);
  return (
    <li>
      <div className="flex flex-wrap items-start gap-3 px-4 py-3">
        <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} details of ${item.incident_reference}`} className="mt-0.5 rounded p-0.5 text-slate-500 hover:bg-slate-100">
          {open ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
        </button>
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2">
            <Link to={`/records/incidents/${item.incident_id}`} className="font-mono text-xs font-medium text-brand-700 hover:underline">
              {item.incident_reference}
            </Link>
            <span className="text-xs text-slate-500">Primary:</span> <DepartmentLabel code={item.primary_department} />
            {item.uses_simulated_data ? <Badge tone="danger">Uses simulated data</Badge> : null}
            {!item.location_available ? <Badge tone="warning">No location</Badge> : null}
          </p>
          <p className="mt-1 text-sm text-slate-800">{item.summary}</p>
          <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-slate-500">Departments involved:</span>
            {item.relevant_departments.map((d) => (
              <span key={d} className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                <DepartmentIcon code={d} className="size-3" /> {DEPARTMENTS.find((x) => x.code === d)?.name}
              </span>
            ))}
          </p>
        </div>
        <dl className="flex flex-wrap gap-1.5 text-xs">
          {(['VERIFIED_DEPENDENCY', 'POSSIBLE_IMPACT', 'SPATIAL_PROXIMITY', 'UNKNOWN'] as const).map((cls) => (
            <div key={cls} className="flex items-center gap-1">
              <dt><Badge tone={FINDING_CLASS[cls].tone}>{FINDING_CLASS[cls].label}</Badge></dt>
              <dd className="font-semibold tabular-nums text-slate-900">{item.counts[cls]}</dd>
            </div>
          ))}
        </dl>
      </div>
      {open ? (
        <div className="border-t border-slate-100 bg-slate-50/50 px-4 py-4 sm:pl-12">
          <CoordinationDetail incidentId={item.incident_id} />
        </div>
      ) : null}
    </li>
  );
}

type ConflictAction = { conflict: ConflictOut; kind: 'acknowledge' | 'resolve' | 'dismiss' | 'reopen' };

function ConflictDialog({ action, onClose }: { action: ConflictAction | null; onClose: () => void }) {
  const [note, setNote] = useState('');
  const [resolution, setResolution] = useState<ConflictResolution>('COORDINATED');
  const mutation = useServerAction(
    async () => {
      const id = action!.conflict.conflict_id;
      if (action!.kind === 'acknowledge') return serverApi.acknowledgeConflict(id, note.trim());
      if (action!.kind === 'resolve') return serverApi.resolveConflict(id, resolution, note.trim());
      if (action!.kind === 'dismiss') return serverApi.dismissConflict(id, note.trim());
      return serverApi.reopenConflict(id, note.trim());
  });
  const close = () => {
    setNote('');
    mutation.reset();
    onClose();
  };
  const needsReason = action?.kind !== 'acknowledge';
  const titles = { acknowledge: 'Acknowledge the conflict', resolve: 'Record how the conflict was resolved', dismiss: 'Dismiss the conflict as not real', reopen: 'Reopen the conflict' };
  return (
    <Dialog
      open={action !== null}
      onClose={close}
      title={action ? titles[action.kind] : ''}
      description={action ? `${action.conflict.works.map((w) => w.reference).join(' and ')}. Recorded only: no planned work is changed.` : undefined}
      submitLabel="Confirm"
      submitDisabled={needsReason && note.trim().length < MIN_REASON}
      pending={mutation.isPending}
      error={mutation.error}
      onSubmit={() => mutation.mutate(undefined, { onSuccess: close })}
    >
      {action?.kind === 'resolve' ? (
        <Field label="Resolution" htmlFor="conflict-resolution">
          <select id="conflict-resolution" className={inputClass} value={resolution} onChange={(e) => setResolution(e.target.value as ConflictResolution)}>
            {(['RESCHEDULED', 'COMBINED', 'COORDINATED', 'ACCEPTED'] as const).map((r) => (
              <option key={r} value={r}>{humanize(r)}</option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field label={needsReason ? 'Reason' : 'Note (optional)'} htmlFor="conflict-note" hint={needsReason ? reasonHint(note) : 'Kept in the conflict history.'}>
        <textarea id="conflict-note" rows={3} maxLength={2000} className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
    </Dialog>
  );
}

function Conflicts({ department }: { department: DepartmentCode | '' }) {
  const { user } = useSession();
  const [statuses, setStatuses] = useState<ConflictStatus[]>(['OPEN', 'ACKNOWLEDGED']);
  const [offset, setOffset] = useState(0);
  const [action, setAction] = useState<ConflictAction | null>(null);
  const query = useConflicts({ status: statuses, department: department || undefined, limit: PAGE_SIZE, offset });
  const detect = useServerAction(() => serverApi.detectConflicts());

  return (
    <Panel
      title="Planned-work conflicts"
      description="Overlapping planned works between departments, detected by schedule, location, roads, services and infrastructure."
      actions={
        <>
          <select aria-label="Conflict status" className={`${inputClass} !w-auto !py-1 text-xs`} value={statuses.join(',')} onChange={(e) => { setStatuses(e.target.value.split(',') as ConflictStatus[]); setOffset(0); }}>
            <option value="OPEN,ACKNOWLEDGED">Needs attention</option>
            <option value="RESOLVED">Resolved</option>
            <option value="DISMISSED,CLEARED">Dismissed or cleared</option>
            <option value="OPEN,ACKNOWLEDGED,RESOLVED,DISMISSED,CLEARED">All</option>
          </select>
          {user.scope === 'CITY' ? (
            <Button className="!py-1 text-xs" onClick={() => detect.mutate(undefined)} disabled={detect.isPending}>
              {detect.isPending ? <Spinner className="size-3" /> : <Radar className="size-3.5" aria-hidden />} Detect now
            </Button>
          ) : null}
        </>
      }
    >
      {detect.isError ? <p role="alert" className="px-4 pt-3 text-xs text-red-700">{(detect.error as Error).message}</p> : null}
      {query.isPending ? (
        <SkeletonRows rows={3} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : query.data.items.length === 0 ? (
        <EmptyState title="No conflicts here">Conflicts between planned works appear after detection runs.</EmptyState>
      ) : (
        <ul className="divide-y divide-slate-100">
          {query.data.items.map((c) => (
            <li key={c.conflict_id} className="space-y-2 px-4 py-3">
              <p className="flex flex-wrap items-center gap-2">
                <Badge tone={c.certainty === 'CONFIRMED' ? 'danger' : 'warning'}>{c.certainty === 'CONFIRMED' ? 'Confirmed conflict' : 'Potential conflict'}</Badge>
                <Badge tone={SEVERITY_TONE[c.severity]}>{SEVERITY_LABEL[c.severity]}</Badge>
                <Badge tone={CONFLICT_STATUS_TONE[c.status]} dot>{humanize(c.status)}</Badge>
                {c.cross_department ? <Badge tone="info">Cross-department</Badge> : null}
                {c.uses_simulated_data ? <Badge tone="danger">Simulated data</Badge> : null}
              </p>
              <ul className="grid gap-2 md:grid-cols-2">
                {c.works.map((w) => (
                  <li key={w.id} className="rounded-md border border-slate-200 p-2 text-xs">
                    <Link to={`/records/planned-works/${w.id}`} className="font-medium text-slate-900 hover:underline">{w.title}</Link>
                    <p className="mt-0.5 text-slate-500">
                      <Reference value={w.reference} /> · {humanize(w.department)} · {formatDateTime(w.planned_start)} – {w.end_known ? formatDateTime(w.planned_end) : 'end unknown'}
                    </p>
                  </li>
                ))}
              </ul>
              <p className="text-sm text-slate-800">{c.explanation.summary}</p>
              <Bullets items={c.grounds.map((g) => `${humanize(g.type)} (${g.certainty === 'CONFIRMED' ? 'confirmed' : 'potential'}): ${g.explanation}`)} className="text-xs" />
              {c.explanation.proximity_note ? <p className="text-xs text-slate-500">{c.explanation.proximity_note}</p> : null}
              {c.alternatives.length ? (
                <details className="text-xs">
                  <summary className="cursor-pointer font-medium text-slate-700">{c.alternatives.length} scheduling alternative(s)</summary>
                  <Bullets items={c.alternatives.map((a) => `${humanize(a.kind)} ${a.work_reference}: ${formatDateTime(a.proposed_start)} – ${formatDateTime(a.proposed_end)}. ${a.reason}`)} className="mt-1 text-xs" />
                </details>
              ) : null}
              {c.status_note ? (
                <p className="text-xs text-slate-500">
                  {humanize(c.status)} by <PersonName id={c.status_changed_by} />{c.status_changed_at ? ` ${formatDateTime(c.status_changed_at)}` : ''}: “{c.status_note}”{c.resolution ? ` (${humanize(c.resolution)})` : ''}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                {c.status === 'OPEN' ? <Button className="!py-1 text-xs" onClick={() => setAction({ conflict: c, kind: 'acknowledge' })}>Acknowledge</Button> : null}
                {c.status === 'OPEN' || c.status === 'ACKNOWLEDGED' ? (
                  <>
                    <Button className="!py-1 text-xs" onClick={() => setAction({ conflict: c, kind: 'resolve' })}>Record resolution</Button>
                    <Button variant="ghost" className="!py-1 text-xs" onClick={() => setAction({ conflict: c, kind: 'dismiss' })}>Dismiss</Button>
                  </>
                ) : null}
                {c.status === 'RESOLVED' || c.status === 'DISMISSED' ? <Button variant="ghost" className="!py-1 text-xs" onClick={() => setAction({ conflict: c, kind: 'reopen' })}>Reopen</Button> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      {query.data ? <Pagination total={query.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      <ConflictDialog action={action} onClose={() => setAction(null)} />
    </Panel>
  );
}

export function CoordinationPage() {
  const [department, setDepartment] = useState<DepartmentCode | ''>('');
  const [offset, setOffset] = useState(0);
  const query = useCoordinations({ department: department || undefined, limit: PAGE_SIZE, offset });

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader title="Cross-department coordination" description="Which departments each incident concerns, what they share, where their work conflicts, and who is responsible." />

      <div role="group" aria-label="Department" className="flex flex-wrap gap-2">
        {[{ code: '' as const, name: 'All departments' }, ...DEPARTMENTS].map((d) => (
          <button
            key={d.code || 'all'}
            aria-pressed={department === d.code}
            onClick={() => {
              setDepartment(d.code);
              setOffset(0);
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm ring-1 ring-inset ${department === d.code ? 'bg-brand-700 text-white ring-brand-700' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}
          >
            {d.code ? <DepartmentIcon code={d.code} className="size-4" /> : null} {d.name}
          </button>
        ))}
      </div>

      <Notice title="How to read the evidence">
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          {(['VERIFIED_DEPENDENCY', 'POSSIBLE_IMPACT', 'SPATIAL_PROXIMITY', 'UNKNOWN'] as const).map((cls) => (
            <span key={cls}>
              <strong className="font-semibold">{FINDING_CLASS[cls].label}:</strong> {FINDING_CLASS[cls].meaning}
            </span>
          ))}
        </span>
      </Notice>

      <Panel title="Incidents with a cross-department analysis" description="The latest analysis of each incident, newest first. Only departments the evidence concerns are listed.">
        {query.isPending ? (
          <SkeletonRows rows={5} />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <EmptyState title="No cross-department analyses yet">Run one from an incident’s page (AI impact analysis → Potentially affected departments).</EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {query.data.items.map((item) => (
              <CoordinationRow key={item.coordination_id} item={item} />
            ))}
          </ul>
        )}
        {query.data ? <Pagination total={query.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      </Panel>

      <Conflicts department={department} />
    </div>
  );
}
