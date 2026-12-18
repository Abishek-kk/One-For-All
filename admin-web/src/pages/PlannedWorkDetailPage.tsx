import { Play, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { serverApi } from '@/api/endpoints';
import type { PlannedWorkStatus } from '@/api/types';
import { hasPermission, useSession } from '@/auth/useAuth';
import { EvidenceList, MissingInformation, ReliabilityPanel, SourceTag } from '@/components/ai/AiBlocks';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { PLANNED_WORK_COLOR } from '@/components/map/mapStyles';
import { Coordinates } from '@/components/records/Cells';
import { LocationMap, Photos, StatusDialog } from '@/components/records/RecordParts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Bullets, Facts, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { PersonName } from '@/components/ui/PersonName';
import { useConflicts, usePlannedWork, usePlannedWorkDecision, usePlans, useServerAction } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';
import { ACTION_PRIORITY_TONE, actionDepartmentName, CONFLICT_STATUS_TONE, PLAN_STATUS_LABEL, PLAN_STATUS_TONE, RISK_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

/** The server's allowed planned-work status changes (backend planned_work_service.TRANSITIONS). */
const TRANSITIONS: Partial<Record<PlannedWorkStatus, PlannedWorkStatus[]>> = {
  PENDING: ['UNDER_REVIEW', 'APPROVED', 'REJECTED'],
  UNDER_REVIEW: ['APPROVED', 'REJECTED'],
  MODIFICATION_REQUESTED: ['UNDER_REVIEW', 'REJECTED'],
  APPROVED: ['IN_PROGRESS'],
  IN_PROGRESS: ['COMPLETED'],
};

export function PlannedWorkDetailPage() {
  const { workId = '' } = useParams();
  const navigate = useNavigate();
  const { user } = useSession();
  const work = usePlannedWork(workId);
  const decision = usePlannedWorkDecision(workId);
  const conflicts = useConflicts({ work_id: workId, limit: 20 });
  const plans = usePlans({ planned_work_id: workId, limit: 10 });
  const [changingStatus, setChangingStatus] = useState(false);
  const preflight = useServerAction(() => serverApi.analyzePlannedWork(workId));
  const generate = useServerAction(() => serverApi.generatePlan({ planned_work_id: workId }), (plan) => navigate(`/ai-recommendations/${plan.plan_id}`));

  if (work.isPending) return <SkeletonRows rows={10} />;
  if (work.isError) return <ErrorState error={work.error} onRetry={() => work.refetch()} />;
  const w = work.data;
  const canReview = hasPermission(user, 'submission:review');
  const d = decision.data;

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader
        back={{ to: '/records?kind=planned', label: 'All records' }}
        title={w.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Reference value={w.work_number} />
            <Badge tone={STATUS_TONE[w.status]} dot>{STATUS_LABEL[w.status]}</Badge>
          </span>
        }
        actions={
          canReview ? (
            <>
              {TRANSITIONS[w.status]?.length ? <Button onClick={() => setChangingStatus(true)}>Change status</Button> : null}
              {hasPermission(user, 'action_plan:review') ? (
                <Button variant="primary" onClick={() => generate.mutate(undefined)} disabled={generate.isPending}>
                  {generate.isPending ? <Spinner /> : <Sparkles className="size-4" aria-hidden />} Generate action plan
                </Button>
              ) : null}
            </>
          ) : null
        }
      />
      {generate.isError ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{(generate.error as Error).message}</p> : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title="Planned-work request">
          <div className="space-y-4 p-4">
            <p className="whitespace-pre-line text-sm leading-6 text-slate-800">{w.description}</p>
            <Facts
              columns={3}
              items={[
                ['Work type', humanize(w.work_type)],
                ['Department', <DepartmentLabel key="d" code={w.department.code} />],
                ['Submitted by', w.submitted_by ? <PersonName key="sb" id={w.submitted_by} detailed /> : null],
                ['Planned start', formatDateTime(w.planned_start)],
                ['Planned end', formatDateTime(w.planned_end)],
                ['Submitted', formatDateTime(w.created_at)],
                ['Coordinates (EPSG:4326)', <Coordinates key="c" latitude={w.latitude} longitude={w.longitude} />],
                ['Location', w.location_description],
                ['Needs from other departments', w.coordination_requirements?.length ? w.coordination_requirements.map(humanize).join(', ') : 'None declared'],
              ]}
            />
            {w.notes ? <p className="text-xs text-slate-600">Notes: {w.notes}</p> : null}
          </div>
        </Panel>
        <Panel title="City map">
          {w.latitude != null && w.longitude != null ? <LocationMap latitude={w.latitude} longitude={w.longitude} color={PLANNED_WORK_COLOR} title={w.title} department={w.department.code} /> : <EmptyState title="No location recorded" />}
        </Panel>
      </div>

      <Panel title="Submitted photographs" description={`${w.evidence?.length ?? 0} attached`}>
        <Photos evidence={w.evidence ?? []} />
      </Panel>

      <Panel
        title="Central agent preflight check"
        description="Infrastructure, dependencies, public facilities, overlapping works and active incidents in the work’s window. It never approves or rejects the work."
        actions={
          canReview ? (
            <Button onClick={() => preflight.mutate(undefined)} disabled={preflight.isPending}>
              {preflight.isPending ? <Spinner /> : <Play className="size-4" aria-hidden />} {d ? 'Run again' : 'Run preflight check'}
            </Button>
          ) : null
        }
      >
        {preflight.isError ? <p role="alert" className="px-4 pt-3 text-xs text-red-700">{(preflight.error as Error).message}</p> : null}
        {decision.isPending ? (
          <SkeletonRows rows={4} />
        ) : decision.isError ? (
          <ErrorState error={decision.error} onRetry={() => decision.refetch()} />
        ) : !d ? (
          <EmptyState title="No preflight check yet" />
        ) : (
          <div className="space-y-4 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={RISK_TONE[d.risk_level]} dot>{humanize(d.risk_level)} risk</Badge>
              <span className="text-xs text-slate-500">Checked {formatDateTime(d.generated_at)}</span>
            </div>
            <p className="text-sm text-slate-800">{d.summary}</p>
            {d.ai_explanation.status === 'SUCCEEDED' && d.ai_explanation.summary ? (
              <div className="rounded-md bg-brand-50 p-3 text-xs text-brand-900">
                <SourceTag ai label={d.ai_explanation.label} />
                <p className="mt-1">{d.ai_explanation.summary}</p>
              </div>
            ) : null}
            {d.overlapping_activities.length ? (
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Overlapping activities</p>
                <ul className="space-y-1 text-xs text-slate-700">
                  {d.overlapping_activities.map((o) => (
                    <li key={o.entity_id}>
                      <Link to={o.entity_type === 'INCIDENT' ? `/records/incidents/${o.entity_id}` : `/records/planned-works/${o.entity_id}`} className="font-medium text-brand-700 hover:underline">
                        {o.reference}
                      </Link>{' '}
                      {o.title} · {humanize(o.department)} · {Math.round(o.distance_meters)} m · {o.reliability_status.toLowerCase()}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Recommended coordination</p>
              <ul className="space-y-1.5">
                {d.recommended_actions.map((a) => (
                  <li key={a.action_id} className="flex flex-wrap items-start gap-2 text-sm">
                    <Badge tone={ACTION_PRIORITY_TONE[a.priority]}>{humanize(a.priority)}</Badge>
                    <span className="text-xs font-medium text-slate-600">{actionDepartmentName(a.department)}</span>
                    <span className="min-w-0 flex-1 text-slate-800">{a.action}</span>
                  </li>
                ))}
              </ul>
            </div>
            <ReliabilityPanel reliability={d.data_reliability} confidence={null} />
            <MissingInformation items={d.missing_information} />
            <EvidenceList items={d.supporting_evidence} />
          </div>
        )}
      </Panel>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Conflicts with other planned work">
          {conflicts.isPending ? (
            <SkeletonRows rows={2} />
          ) : conflicts.isError ? (
            <ErrorState error={conflicts.error} onRetry={() => conflicts.refetch()} compact />
          ) : conflicts.data.items.length === 0 ? (
            <EmptyState title="No recorded conflicts">Detection runs from the Cross-Department Coordination page.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {conflicts.data.items.map((c) => (
                <li key={c.conflict_id} className="space-y-1 px-4 py-3 text-sm">
                  <p className="flex flex-wrap gap-2">
                    <Badge tone={c.certainty === 'CONFIRMED' ? 'danger' : 'warning'}>{c.certainty === 'CONFIRMED' ? 'Confirmed' : 'Potential'}</Badge>
                    <Badge tone={SEVERITY_TONE[c.severity]}>{SEVERITY_LABEL[c.severity]}</Badge>
                    <Badge tone={CONFLICT_STATUS_TONE[c.status]} dot>{humanize(c.status)}</Badge>
                  </p>
                  <p className="text-slate-800">{c.explanation.summary}</p>
                  <Bullets items={c.works.filter((x) => x.id !== workId).map((x) => `With ${x.reference}: ${x.title} (${humanize(x.department)})`)} className="text-xs" />
                </li>
              ))}
            </ul>
          )}
          <p className="border-t border-slate-100 px-4 py-2 text-xs">
            <Link to="/coordination" className="font-medium text-brand-700 hover:underline">Manage conflicts on the coordination page</Link>
          </p>
        </Panel>
        <Panel title="Action plans">
          {plans.isPending ? (
            <SkeletonRows rows={2} />
          ) : plans.isError ? (
            <ErrorState error={plans.error} onRetry={() => plans.refetch()} compact />
          ) : plans.data.items.length === 0 ? (
            <EmptyState title="No action plan yet" />
          ) : (
            <ul className="divide-y divide-slate-100">
              {plans.data.items.map((p) => (
                <li key={p.plan_id}>
                  <Link to={`/ai-recommendations/${p.plan_id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-slate-50">
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900">{p.title}</span>
                    <Badge tone={PLAN_STATUS_TONE[p.status]}>{PLAN_STATUS_LABEL[p.status]}</Badge>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <StatusDialog
        current={w.status}
        currentLabel={STATUS_LABEL[w.status]}
        options={TRANSITIONS[w.status] ?? []}
        labels={STATUS_LABEL}
        noteRequiredFor={['REJECTED']}
        open={changingStatus}
        onClose={() => setChangingStatus(false)}
        submit={(status, note) => serverApi.setPlannedWorkStatus(workId, status, note)}
      />
    </div>
  );
}
