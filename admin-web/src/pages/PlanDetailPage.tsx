import { Check, Lock, PencilLine, Siren, X } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import type { PlanDocument } from '@/api/aiTypes';
import { hasPermission, useSession } from '@/auth/useAuth';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { EvidenceList, MissingInformation, ReliabilityPanel, SourceTag, SubHeading } from '@/components/ai/AiBlocks';
import { PriorityBadge } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Bullets, Facts, MissingEndpoint, Notice, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { ErrorState, SkeletonRows } from '@/components/ui/States';
import { usePlan, usePlanHistory } from '@/data/live';
import { PLAN_DECISION_ENDPOINTS } from '@/lib/missingEndpoints';
import { formatDateTime, humanize } from '@/lib/format';
import { ACTION_PRIORITY_TONE, actionDepartmentName, actorLabel, CONFIDENCE_LABEL, CONFIDENCE_TONE, PLAN_STATUS_LABEL, PLAN_STATUS_TONE, RISK_TONE } from '@/lib/labels';

/** The plan's actions grouped by dependency stage, in execution order. */
export function ActionSequence({ plan }: { plan: PlanDocument }) {
  const stages = [...new Set(plan.actions.map((a) => a.stage))].sort((a, b) => a - b);
  return (
    <ol className="space-y-4">
      {stages.map((stage) => (
        <li key={stage}>
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Stage {stage}
            {stage > stages[0] ? ' · after the stage before' : ' · can start first'}
          </p>
          <ul className="space-y-2">
            {plan.actions
              .filter((a) => a.stage === stage)
              .sort((a, b) => a.sequence - b.sequence)
              .map((a) => (
                <li key={a.action_id} className="rounded-md border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="flex size-6 items-center justify-center rounded bg-slate-100 text-xs font-semibold tabular-nums text-slate-700" aria-label={`Step ${a.sequence}`}>
                      {a.sequence}
                    </span>
                    <Badge tone={ACTION_PRIORITY_TONE[a.priority]}>{humanize(a.priority)}</Badge>
                    <Badge tone="neutral">{humanize(a.kind)}</Badge>
                    <span className="text-xs font-medium text-slate-700">Responsible: {actionDepartmentName(a.department)}</span>
                    {a.verification_required ? <Badge tone="warning">Verification required</Badge> : null}
                    {!a.executable ? <Badge tone="muted">Not executable as a task</Badge> : null}
                    {a.source === 'ADMINISTRATOR' ? <Badge tone="info">Edited by an administrator</Badge> : null}
                  </div>
                  <p className="mt-2 text-sm text-slate-900">{a.description}</p>
                  <p className="mt-1 text-xs text-slate-600">{a.reason}</p>
                  <p className="mt-1.5 text-xs text-slate-500">
                    {humanize(a.schedule.timing)}
                    {a.schedule.target_by ? ` · by ${formatDateTime(a.schedule.target_by)}` : ''}
                    {a.schedule.not_before ? ` · not before ${formatDateTime(a.schedule.not_before)}` : ''}
                    {a.depends_on?.length ? ` · after ${a.depends_on.join(', ')}` : ''} · {a.schedule.basis}
                  </p>
                  {a.verification_requirement ? <p className="mt-1 text-xs text-amber-800">Verify: {a.verification_requirement}</p> : null}
                  {a.instructions ? <p className="mt-1 text-xs text-slate-700">Instructions: {a.instructions}</p> : null}
                </li>
              ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

export function PlanDetailPage() {
  const { planId = '' } = useParams();
  const { user } = useSession();
  const plan = usePlan(planId);
  const history = usePlanHistory(planId);

  if (plan.isPending) return <SkeletonRows rows={10} />;
  if (plan.isError) return <ErrorState error={plan.error} onRetry={() => plan.refetch()} />;
  const p = plan.data;
  const doc = p.plan;
  const subjectLink = doc.subject.type === 'INCIDENT' ? `/records/incidents/${doc.subject.id}` : `/records/planned-works/${doc.subject.id}`;
  const canDecide = hasPermission(user, 'action_plan:decide');
  const pending = p.status === 'PENDING_APPROVAL';

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader
        back={{ to: '/ai-recommendations', label: 'AI recommendations' }}
        title={doc.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Reference value={p.plan_number} />
            <Badge tone={PLAN_STATUS_TONE[p.status]} dot>{PLAN_STATUS_LABEL[p.status]}</Badge>
            <span className="text-xs">Version {p.version} · generated {formatDateTime(p.generated_at)}</span>
            {p.approved_by ? <span className="text-xs">Approved by {actorLabel(p.approved_by, user.id)} {p.approved_at ? formatDateTime(p.approved_at) : ''}</span> : null}
          </span>
        }
      />

      {/* Decision bar */}
      <section aria-label="Administrator decision" className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-2">
          <p className="mr-auto text-sm font-medium text-slate-800">
            {pending ? 'This plan awaits an administrator decision.' : `Decision recorded: ${PLAN_STATUS_LABEL[p.status]}.`}
          </p>
          <Button disabled title="The server has no endpoint to record this decision yet">
            <Check className="size-4" aria-hidden /> Accept
          </Button>
          <Button disabled title="The server has no endpoint to record this decision yet">
            <X className="size-4" aria-hidden /> Reject
          </Button>
          <Button disabled title="The server has no endpoint to record this decision yet">
            <PencilLine className="size-4" aria-hidden /> Modify
          </Button>
        </div>
        <div className="mt-3">
          <MissingEndpoint feature="Plan decisions" endpoints={PLAN_DECISION_ENDPOINTS}>
            {canDecide ? 'Your role may decide on plans (action_plan:decide), ' : 'Your role does not include deciding on plans, and '}
            the server does not offer the decision endpoints yet, so no decision can be recorded from the console. Nothing is approved by
            reviewing the plan here.
          </MissingEndpoint>
        </div>
      </section>

      {doc.recommended_priority.emergency ? (
        <Notice tone="danger" title="Emergency">
          {doc.recommended_priority.escalation_level ? `${humanize(doc.recommended_priority.escalation_level)} escalation. ` : ''}
          {doc.recommended_priority.reasons.join(' ')}
        </Notice>
      ) : null}
      {!doc.validation.valid ? (
        <Notice tone="danger" title="This plan failed validation">
          <Bullets items={doc.validation.errors} className="text-xs" />
        </Notice>
      ) : doc.validation.warnings.length ? (
        <Notice tone="warning" title="Validation warnings">
          <Bullets items={doc.validation.warnings} className="text-xs" />
        </Notice>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <Panel title="Incident details" actions={<Link to={subjectLink} className="text-xs font-medium text-brand-700 hover:underline">Open the {doc.subject.type === 'INCIDENT' ? 'incident' : 'planned work'}</Link>}>
            <div className="space-y-3 p-4">
              <p className="text-sm text-slate-800">{doc.incident_summary}</p>
              <p className="text-sm text-slate-600">{doc.problem_statement}</p>
              <Facts
                columns={3}
                items={[
                  ['Subject', <span key="s"><Reference value={doc.subject.reference} /> {doc.subject.title}</span>],
                  ['Department', <DepartmentLabel key="d" code={doc.subject.department} />],
                  ['Risk', <Badge key="r" tone={RISK_TONE[doc.risk_level]}>{humanize(doc.risk_level)}</Badge>],
                  ['Confidence', <Badge key="c" tone={CONFIDENCE_TONE[doc.confidence_level]}>{CONFIDENCE_LABEL[doc.confidence_level]}</Badge>],
                  ['Built from decision', <span key="g" className="text-xs">{formatDateTime(doc.generation.generated_at)} · AI {humanize(doc.generation.ai_status).toLowerCase()}</span>],
                ]}
              />
              {doc.generation.ai_summary ? (
                <div className="rounded-md bg-brand-50 p-3 text-xs text-brand-900">
                  <SourceTag ai />
                  <p className="mt-1">{doc.generation.ai_summary}</p>
                </div>
              ) : null}
            </div>
          </Panel>

          <Panel title="Suggested actions and sequence" description={`${doc.actions.length} actions in ${new Set(doc.actions.map((a) => a.stage)).size} dependency stages. Execution order: ${doc.execution_order.join(' → ')}`}>
            <div className="p-4">
              <ActionSequence plan={doc} />
            </div>
          </Panel>

          <Panel title="Possible alternatives">
            <div className="p-4">
              {doc.alternatives.length ? (
                <ul className="space-y-2">
                  {doc.alternatives.map((a) => (
                    <li key={a.alternative_id} className="rounded-md border border-slate-200 p-3 text-sm">
                      <p className="flex flex-wrap items-center gap-2">
                        {a.recommended ? <Badge tone="success">Recommended</Badge> : null}
                        <span className="text-slate-900">{a.description}</span>
                      </p>
                      <p className="mt-1 text-xs text-slate-600">
                        Protects: {a.protects.map(humanize).join(', ') || '—'} · Compromises: {a.compromises.map(humanize).join(', ') || '—'}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">The central agent found no conflicting options needing an alternative.</p>
              )}
            </div>
          </Panel>

          <Panel title="Risks and precautions">
            <div className="p-4">
              {doc.risks_and_precautions.length ? (
                <ul className="space-y-2">
                  {doc.risks_and_precautions.map((r) => (
                    <li key={r.risk_id} className="text-sm">
                      <p className="flex items-start gap-2 text-slate-900">
                        <SourceTag ai={r.source === 'AI'} label={r.source === 'AI' ? 'AI' : 'Rule'} /> {r.description}
                      </p>
                      {r.precaution ? <p className="ml-1 mt-0.5 text-xs text-slate-600">Precaution: {r.precaution}</p> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">None recorded.</p>
              )}
            </div>
          </Panel>

          <Panel title="Supporting evidence">
            <div className="p-4">
              <EvidenceList items={doc.supporting_evidence} />
            </div>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Recommended priority">
            <div className="space-y-2 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <PriorityBadge level={doc.recommended_priority.level} />
                <span className="text-xs text-slate-500">
                  From {humanize(doc.recommended_priority.source).toLowerCase()}
                  {doc.recommended_priority.rank ? ` · rank ${doc.recommended_priority.rank}` : ''}
                </span>
              </div>
              <p className="text-sm text-slate-700">{doc.priority_explanation}</p>
              {doc.recommended_priority.override_reason ? <p className="text-xs text-slate-600">Override reason: {doc.recommended_priority.override_reason}</p> : null}
              <Bullets items={doc.recommended_priority.reasons} className="text-xs" />
            </div>
          </Panel>

          <Panel title="Participating departments">
            <ul className="divide-y divide-slate-100">
              {doc.participating_departments.map((d) => (
                <li key={d.department} className="px-4 py-3">
                  <p className="flex items-center justify-between gap-2">
                    <DepartmentLabel code={d.department} />
                    <Badge tone={d.role === 'PRIMARY' ? 'info' : 'neutral'}>{humanize(d.role)}</Badge>
                  </p>
                  <p className="mt-1 text-xs text-slate-600">{d.reason}</p>
                  <p className="mt-0.5 text-[11px] text-slate-500">Responsible for {d.action_ids.join(', ') || 'no actions'}</p>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Proposed schedule">
            <div className="space-y-2 p-4">
              <Facts
                columns={1}
                items={[
                  ['Basis', humanize(doc.proposed_schedule.basis)],
                  ...(doc.proposed_schedule.response_target_hours != null ? [['Response target', `${doc.proposed_schedule.response_target_hours} h`] as [string, string]] : []),
                  ...(doc.proposed_schedule.respond_by ? [['Respond by', formatDateTime(doc.proposed_schedule.respond_by)] as [string, string]] : []),
                  ...(doc.proposed_schedule.work_start ? [['Work window', `${formatDateTime(doc.proposed_schedule.work_start)} – ${doc.proposed_schedule.work_end ? formatDateTime(doc.proposed_schedule.work_end) : 'open'}`] as [string, string]] : []),
                ]}
              />
              <Bullets items={doc.proposed_schedule.notes} className="text-xs" />
              <p className="text-xs text-slate-500">
                <Lock className="mr-1 inline size-3" aria-hidden />
                {doc.resources.note}
              </p>
            </div>
          </Panel>

          <Panel title="Data limitations and uncertainty">
            <div className="space-y-3 p-4">
              <ReliabilityPanel reliability={doc.data_reliability} confidence={null} />
              <MissingInformation items={doc.missing_information} />
            </div>
          </Panel>

          <Panel title="Version and decision history" description="Version 1 is the original AI-generated plan; every version is kept.">
            {history.isPending ? (
              <SkeletonRows rows={3} />
            ) : history.isError ? (
              <ErrorState error={history.error} onRetry={() => history.refetch()} compact />
            ) : (
              <div className="p-4">
                <SubHeading>Versions</SubHeading>
                <ol className="space-y-2">
                  {history.data.versions.map((v) => (
                    <li key={v.version} className="text-xs">
                      <p className="font-medium text-slate-900">
                        v{v.version} · {humanize(v.change_type)}
                      </p>
                      <p className="text-slate-500">
                        {actorLabel(v.created_by, user.id)} · {formatDateTime(v.created_at)}
                        {v.reason ? ` · “${v.reason}”` : ''}
                      </p>
                    </li>
                  ))}
                </ol>
                <div className="mt-4">
                  <SubHeading>Approval records</SubHeading>
                  {history.data.approvals.length ? (
                    <ol className="space-y-2">
                      {history.data.approvals.map((a) => (
                        <li key={a.approval_id} className="text-xs">
                          <p className="font-medium text-slate-900">{humanize(a.decision)}</p>
                          <p className="text-slate-500">
                            {a.reviewed_by ? `${actorLabel(a.reviewed_by, user.id)} · ${a.reviewed_at ? formatDateTime(a.reviewed_at) : ''}` : `Requested ${formatDateTime(a.created_at)}`}
                            {a.comments ? ` · “${a.comments}”` : ''}
                          </p>
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <p className="text-xs text-slate-500">No approval records yet.</p>
                  )}
                </div>
              </div>
            )}
          </Panel>

          {doc.administrator_instructions?.length ? (
            <Panel title="Instructions for administrators">
              <div className="p-4">
                <Bullets items={doc.administrator_instructions} className="text-xs" />
              </div>
            </Panel>
          ) : null}
          <p className="flex items-center gap-1.5 text-xs text-slate-500">
            <Siren className="size-3.5" aria-hidden /> Plans are recommendations. Nothing is executed until approved and assigned.
          </p>
        </div>
      </div>
    </div>
  );
}
