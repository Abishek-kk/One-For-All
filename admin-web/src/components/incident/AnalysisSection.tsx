import { Bot, Play, RefreshCw, Siren } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';

import { INCIDENT_CATEGORIES, type AnalysisResponse, type CoordinationOut, type IncidentAnalysisStatus, type IncidentCategory, type PriorityExplanation } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import { hasPermission, useSession } from '@/auth/useAuth';
import { CascadeFlow, CriticalFacilities, DepartmentImpactCards, EvidenceList, FactorBars, FindingGroups, MissingInformation, ReliabilityPanel, SourceTag, SubHeading } from '@/components/ai/AiBlocks';
import { PriorityBadge } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Dialog, Field } from '@/components/ui/Dialog';
import { inputClass } from '@/lib/forms';
import { Bullets, Notice } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { PersonName } from '@/components/ui/PersonName';
import { useServerAction } from '@/data/live';
import { formatDateTime, formatNumber, humanize } from '@/lib/format';
import { CONFIDENCE_LABEL, CONFIDENCE_TONE, RISK_TONE } from '@/lib/labels';
import { SEVERITY_LABEL } from '@/lib/status';

function RunButton({ label, run, disabled }: { label: string; run: () => Promise<unknown>; disabled?: boolean }) {
  const action = useServerAction(run);
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button variant="secondary" onClick={() => action.mutate(undefined)} disabled={disabled || action.isPending}>
        {action.isPending ? <Spinner /> : <Play className="size-4" aria-hidden />} {action.isPending ? 'The central agent is working…' : label}
      </Button>
      {action.isError ? <span className="text-xs text-red-700">{(action.error as Error).message}</span> : null}
    </span>
  );
}

function Block({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t border-slate-100 px-4 py-4 first:border-t-0">
      <SubHeading aside={aside}>{title}</SubHeading>
      {children}
    </section>
  );
}

/** Accept, correct or reject the analysis's classification (POST /intelligence/analyses/{id}/review). */
function ReviewDialog({ analysis, open, onClose }: { analysis: AnalysisResponse; open: boolean; onClose: () => void }) {
  const [decision, setDecision] = useState<'ACCEPTED' | 'CORRECTED' | 'REJECTED'>('ACCEPTED');
  const [category, setCategory] = useState<IncidentCategory | ''>('');
  const [notes, setNotes] = useState('');
  const action = useServerAction(
    () => serverApi.reviewAnalysis(analysis.analysis_id, { decision, corrected_category: decision === 'CORRECTED' ? (category as IncidentCategory) : null, notes: notes.trim() || null }),
    () => onClose(),
  );
  return (
    <Dialog
      open={open}
      onClose={() => {
        action.reset();
        onClose();
      }}
      title="Review the AI classification"
      description={`The analysis classified this incident as “${humanize(analysis.detected_category)}”. Your review is recorded with your name and the time.`}
      submitLabel="Record review"
      submitDisabled={decision === 'CORRECTED' && !category}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(undefined)}
    >
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-slate-800">Decision</legend>
        {(
          [
            ['ACCEPTED', 'Accept the classification'],
            ['CORRECTED', 'Correct the category'],
            ['REJECTED', 'Reject the analysis'],
          ] as const
        ).map(([value, label]) => (
          <label key={value} className="flex items-center gap-2 text-sm text-slate-700">
            <input type="radio" name="review-decision" value={value} checked={decision === value} onChange={() => setDecision(value)} />
            {label}
          </label>
        ))}
      </fieldset>
      {decision === 'CORRECTED' ? (
        <Field label="Correct category" htmlFor="review-category">
          <select id="review-category" className={inputClass} value={category} onChange={(e) => setCategory(e.target.value as IncidentCategory)}>
            <option value="">Choose…</option>
            {INCIDENT_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {humanize(c)}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field label="Notes (optional)" htmlFor="review-notes">
        <textarea id="review-notes" rows={3} maxLength={2000} className={inputClass} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>
    </Dialog>
  );
}

/**
 * The AI impact analysis of one incident: the stored analysis, the central agent's latest
 * decision, its cross-department analysis and the incident's priority explanation. Each part
 * that has not been produced yet says so and offers to run the existing agent.
 */
export function AnalysisSection({
  incidentId,
  status,
  statusQuery,
  coordination,
  priority,
  priorityAi,
  onRequestAiExplanation,
}: {
  incidentId: string;
  status: IncidentAnalysisStatus | undefined;
  statusQuery: { isPending: boolean; isError: boolean; error: unknown; refetch: () => void };
  coordination: CoordinationOut | null | undefined;
  priority: { data: PriorityExplanation | null | undefined; isPending: boolean; isFetching: boolean; aiError?: unknown };
  priorityAi: boolean;
  onRequestAiExplanation: () => void;
}) {
  const { user } = useSession();
  const canReview = hasPermission(user, 'submission:review');
  const [reviewing, setReviewing] = useState(false);

  if (statusQuery.isPending) return <Panel title="AI impact analysis"><SkeletonRows rows={6} /></Panel>;
  if (statusQuery.isError || !status) return <Panel title="AI impact analysis"><ErrorState error={statusQuery.error} onRetry={statusQuery.refetch} /></Panel>;

  const analysis = status.analysis;
  const decision = status.decision ?? null;
  const explanation = priority.data ?? null;

  const header = (
    <span className="flex flex-wrap items-center gap-2">
      {analysis ? <span className="text-xs text-slate-500">Analysed {formatDateTime(analysis.created_at)}</span> : null}
      {canReview && status.can_request_analysis ? <RunButton label={analysis ? 'Re-run analysis' : 'Run analysis'} run={() => serverApi.analyzeIncident(incidentId)} /> : null}
    </span>
  );

  return (
    <Panel
      title="AI impact analysis"
      description="Produced by the Urban ATC central agent (rule-based analysis, with Gemini where configured). Advisory: nothing here is executed."
      actions={header}
      bodyClassName="divide-y divide-slate-100"
    >
      {status.state !== 'COMPLETED' || !analysis ? (
        <div className="p-4">
          <Notice tone={status.state === 'FAILED' ? 'danger' : status.state === 'PENDING' ? 'info' : 'warning'} title={{ PENDING: 'Analysis in progress', FAILED: 'The analysis failed', NOT_ANALYSED: 'Not analysed yet', RESTRICTED: 'Analysis not visible to you', COMPLETED: 'No analysis' }[status.state]}>
            {status.message}
            {status.state === 'PENDING' ? (
              <span className="mt-1 flex items-center gap-2 text-xs">
                <Spinner className="size-3" /> Checking again every {status.poll_after_seconds ?? 5} seconds.
              </span>
            ) : null}
          </Notice>
        </div>
      ) : null}

      {analysis ? (
        <>
          {analysis.requires_immediate_human_review ? (
            <div className="p-4">
              <Notice tone="danger" title="Immediate human review required">
                {analysis.risk.emergency_indicators.length ? `Emergency indicators: ${analysis.risk.emergency_indicators.join(', ')}.` : analysis.risk.explanation}
              </Notice>
            </div>
          ) : null}

          <Block
            title="Incident understanding and classification"
            aside={
              <span className="flex flex-wrap items-center gap-2">
                <Badge tone={analysis.review.status === 'PENDING_REVIEW' ? 'warning' : analysis.review.status === 'REJECTED' ? 'danger' : 'success'}>
                  {analysis.review.status === 'PENDING_REVIEW' ? 'Awaiting administrator review' : <>{humanize(analysis.review.status)} by <PersonName id={analysis.review.reviewed_by} /></>}
                </Badge>
                {canReview && analysis.review.status === 'PENDING_REVIEW' ? (
                  <Button className="!py-1 text-xs" onClick={() => setReviewing(true)}>
                    Review classification
                  </Button>
                ) : null}
              </span>
            }
          >
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-2">
                {decision ? <p className="text-sm text-slate-800">{decision.incident_understanding.problem_statement}</p> : null}
                <p className="text-sm text-slate-700">{analysis.explanation}</p>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-500">Classified as</span>
                  <Badge tone="info">{humanize(analysis.detected_category)}</Badge>
                  <SourceTag ai={analysis.category_source === 'AI'} label={`From ${humanize(analysis.category_source).toLowerCase()}`} />
                  {analysis.review.reviewed_category ? <Badge tone="success">Corrected to {humanize(analysis.review.reviewed_category)}</Badge> : null}
                </div>
                <p className="text-xs text-slate-500">{analysis.classification.explanation}</p>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50/60 p-3">
                <p className="flex items-center gap-2 text-xs font-medium text-slate-600">
                  <Bot className="size-4" aria-hidden /> AI interpretation · {analysis.ai_interpretation.label}
                </p>
                {analysis.ai_interpretation.status === 'SUCCEEDED' || analysis.ai_interpretation.status === 'REUSED' ? (
                  <dl className="mt-2 space-y-1 text-xs">
                    {Object.entries(analysis.ai_interpretation.result ?? {})
                      .filter(([, v]) => typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean')
                      .slice(0, 8)
                      .map(([k, v]) => (
                        <div key={k} className="flex gap-2">
                          <dt className="w-36 shrink-0 text-slate-500">{humanize(k)}</dt>
                          <dd className="text-slate-800">{String(v)}</dd>
                        </div>
                      ))}
                  </dl>
                ) : (
                  <p className="mt-2 text-xs text-slate-600">
                    No AI interpretation for this analysis ({humanize(analysis.ai_interpretation.status)}){analysis.ai_interpretation.error ? `: ${analysis.ai_interpretation.error}` : ''}. The
                    rule-based results below still apply.
                  </p>
                )}
              </div>
            </div>
          </Block>

          <Block title="Recommended priority">
            {priority.isPending ? (
              <SkeletonRows rows={2} />
            ) : explanation ? (
              <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <PriorityBadge level={explanation.effective_level} />
                    <span className="text-xs text-slate-500">Rank {explanation.rank} · score {Math.round(explanation.score)}</span>
                  </div>
                  {explanation.override ? (
                    <p className="text-xs text-slate-600">
                      Overridden from {SEVERITY_LABEL[explanation.computed_level]} by <PersonName id={explanation.override.overridden_by} />: “{explanation.override.reason}”
                    </p>
                  ) : null}
                  {explanation.potential_level !== explanation.computed_level ? (
                    <p className="text-xs text-amber-800">Could be {SEVERITY_LABEL[explanation.potential_level]} if the unknown factors apply.</p>
                  ) : null}
                  <p className="text-xs text-slate-500">{explanation.score_note}</p>
                  {explanation.escalation?.status === 'OPEN' ? (
                    <Notice tone="danger" title={`${explanation.escalation.level === 'EMERGENCY' ? 'Emergency' : 'Urgent'} escalation open`}>
                      {explanation.escalation.rules.map((r) => r.reason).join(' ')}
                    </Notice>
                  ) : null}
                </div>
                <div className="space-y-3">
                  <div>
                    <p className="text-xs font-medium text-slate-600">Why this priority</p>
                    <p className="mt-1 text-sm text-slate-800">{explanation.ranking_reason}</p>
                    <Bullets items={explanation.summary} className="mt-1 text-xs" />
                  </div>
                  {explanation.rules_applied.filter((r) => r.effect === 'RAISED').length ? (
                    <div>
                      <p className="text-xs font-medium text-slate-600">Safety rules that raised the level</p>
                      <Bullets items={explanation.rules_applied.filter((r) => r.effect === 'RAISED').map((r) => `${humanize(r.rule_id)}: ${r.reason}`)} className="mt-1 text-xs" />
                    </div>
                  ) : null}
                  <div className="rounded-md border border-slate-200 p-3">
                    <p className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-slate-600">
                      <span className="flex items-center gap-1.5">
                        <Bot className="size-3.5" aria-hidden /> AI explanation of the evidence
                      </span>
                      {!priorityAi ? (
                        <Button className="!py-1 text-xs" onClick={onRequestAiExplanation}>
                          Ask the central agent
                        </Button>
                      ) : priority.isFetching ? (
                        <span className="flex items-center gap-1 text-slate-500">
                          <Spinner className="size-3" /> Asking…
                        </span>
                      ) : null}
                    </p>
                    {priorityAi && explanation.ai_explanation.status === 'SUCCEEDED' ? (
                      <div className="mt-2 space-y-1 text-xs text-slate-700">
                        <p>{explanation.ai_explanation.summary}</p>
                        <Bullets items={explanation.ai_explanation.key_points} className="text-xs" />
                        {explanation.ai_explanation.data_cautions.length ? <Bullets items={explanation.ai_explanation.data_cautions.map((c) => `Caution: ${c}`)} className="text-xs text-amber-800" /> : null}
                        <p className="text-[11px] text-slate-500">{explanation.ai_explanation.label}. It cannot change the priority or an escalation.</p>
                      </div>
                    ) : priorityAi && priority.aiError ? (
                      <p className="mt-2 text-xs text-red-700">The AI explanation could not be loaded: {(priority.aiError as Error).message}</p>
                    ) : priorityAi && !priority.isFetching ? (
                      <p className="mt-2 text-xs text-slate-600">
                        Not available ({humanize(explanation.ai_explanation.status)}){explanation.ai_explanation.error ? `: ${explanation.ai_explanation.error}` : ''}.
                      </p>
                    ) : !priorityAi ? (
                      <p className="mt-2 text-xs text-slate-500">Optional. The factors below are the basis of the priority either way.</p>
                    ) : null}
                  </div>
                </div>
                <div className="lg:col-span-2">
                  <FactorBars factors={explanation.contributions} />
                </div>
              </div>
            ) : (
              <Notice title="Not prioritised yet">
                This incident is not in a prioritisation run visible to you. Run one on{' '}
                <Link className="font-medium underline" to="/ai-priority">
                  AI Priority Management
                </Link>
                . Until then, its risk level below is the analysis’s own assessment.
              </Notice>
            )}
          </Block>

          <Block title="Risk and safety assessment" aside={<SourceTag ai={false} />}>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={RISK_TONE[analysis.risk.level]} dot>
                {humanize(analysis.risk.level)} risk
              </Badge>
              <Badge tone={CONFIDENCE_TONE[analysis.confidence_level]}>{CONFIDENCE_LABEL[analysis.confidence_level]}</Badge>
              {analysis.risk.provisional ? <Badge tone="warning">Provisional</Badge> : null}
              {analysis.risk.emergency_indicators.length ? (
                <Badge tone="danger">
                  <Siren className="size-3" aria-hidden /> {analysis.risk.emergency_indicators.length} emergency indicator(s)
                </Badge>
              ) : null}
            </div>
            <p className="mt-2 text-sm text-slate-700">{analysis.risk.explanation}</p>
            {decision ? <p className="mt-1 text-sm text-slate-700">{decision.risk_explanation}</p> : null}
            {analysis.risk.breakdown.length ? (
              <table className="mt-3 w-full max-w-2xl text-xs">
                <caption className="sr-only">Risk points by rule</caption>
                <tbody className="divide-y divide-slate-100">
                  {analysis.risk.breakdown.map((r) => (
                    <tr key={r.rule}>
                      <td className="py-1 pr-3 text-slate-600">{humanize(r.rule)}</td>
                      <td className="py-1 pr-3 text-slate-700">{r.detail}</td>
                      <td className="py-1 text-right tabular-nums text-slate-900">+{r.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
            <p className="mt-2 text-xs text-slate-500">{analysis.risk.note}</p>
          </Block>

          <Block
            title="Potentially affected departments"
            aside={coordination === null && canReview ? <RunButton label="Run cross-department analysis" run={() => serverApi.runCoordination(incidentId)} /> : coordination ? <span className="text-xs text-slate-500">Cross-department analysis {formatDateTime(coordination.created_at)}</span> : null}
          >
            <DepartmentImpactCards coordination={coordination ?? null} analysis={analysis} decision={decision} />
            {coordination ? <p className="mt-2 text-sm text-slate-700">{coordination.summary}</p> : null}
          </Block>

          {coordination ? (
            <>
              <Block title="Nearby critical facilities">
                <CriticalFacilities coordination={coordination} />
              </Block>
              <Block title="Infrastructure dependencies and proximity">
                <FindingGroups coordination={coordination} />
                <p className="mt-2 text-xs text-slate-500">
                  Data basis: {formatNumber(coordination.data_basis.real_records)} real and {formatNumber(coordination.data_basis.simulated_records)} simulated records.
                  {coordination.attribution ? ` ${coordination.attribution}` : ''}
                </p>
              </Block>
            </>
          ) : null}

          <Block title="Potential cascading impacts">
            <CascadeFlow analysis={analysis} />
          </Block>

          <Block title="Central agent decision" aside={canReview ? <RunButton label={decision ? 'Run a new decision' : 'Run the central agent'} run={() => serverApi.decideIncident(incidentId)} /> : null}>
            {decision ? (
              <div className="space-y-3">
                <p className="text-sm text-slate-800">{decision.summary}</p>
                {decision.ai_explanation.status === 'SUCCEEDED' && decision.ai_explanation.summary ? (
                  <div className="rounded-md bg-brand-50 p-3 text-xs text-brand-900">
                    <SourceTag ai label={decision.ai_explanation.label} />
                    <p className="mt-1.5">{decision.ai_explanation.summary}</p>
                    <Bullets items={decision.ai_explanation.cautions?.map((c) => `Caution: ${c}`)} className="mt-1 text-xs text-amber-900" />
                  </div>
                ) : null}
                <p className="text-xs text-slate-500">
                  {decision.recommended_actions.length} recommended actions · decided {formatDateTime(decision.generated_at)}. The coordinated action plan built from this decision is reviewed under
                  Action plans below.
                </p>
                {decision.human_review_reasons.length ? <Bullets items={decision.human_review_reasons} className="text-xs" /> : null}
              </div>
            ) : (
              <p className="text-sm text-slate-500">The central agent has not made a coordinated decision for this incident yet.</p>
            )}
          </Block>

          <Block title="Supporting evidence">
            <EvidenceList items={decision?.supporting_evidence.length ? decision.supporting_evidence : analysis.evidence} />
          </Block>

          <Block title="Data reliability and uncertainty">
            <ReliabilityPanel reliability={decision?.data_reliability ?? null} confidence={analysis.confidence} />
          </Block>

          <Block title="Missing or unavailable information">
            <MissingInformation items={[...analysis.missing_information, ...(decision?.missing_information ?? [])]} dataIssues={explanation?.data_issues} />
            {analysis.recommended_verification_actions.length ? (
              <div className="mt-3">
                <p className="text-xs font-medium text-slate-600">Recommended verification</p>
                <Bullets items={analysis.recommended_verification_actions.map((a) => a.action)} className="mt-1 text-xs" />
              </div>
            ) : null}
          </Block>
          <ReviewDialog analysis={analysis} open={reviewing} onClose={() => setReviewing(false)} />
        </>
      ) : status.decision ? null : (
        <div className="flex items-center gap-2 p-4 text-xs text-slate-500">
          <RefreshCw className="size-3.5" aria-hidden /> AI results appear here once the analysis has run.
        </div>
      )}
    </Panel>
  );
}
