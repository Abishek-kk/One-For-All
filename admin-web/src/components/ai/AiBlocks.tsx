/**
 * Presentation of the central agent's stored results. Nothing here computes a result: every
 * value is the server's, and anything the server marks unknown, simulated or unverified is
 * shown that way.
 */
import { ArrowRight, Bot, Building2, Cpu, Database, HelpCircle, Hospital, Link2, MapPin } from 'lucide-react';
import type { ReactNode } from 'react';

import type {
  AnalysisResponse,
  CascadeImpact,
  CoordinationOut,
  DataIssue,
  DataReliability,
  DecisionEvidence,
  DecisionMissingItem,
  DecisionResponse,
  PriorityFactor,
} from '@/api/aiTypes';
import type { DepartmentCode } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { DepartmentIcon } from '@/components/ui/DepartmentIcon';
import { EmptyState } from '@/components/ui/States';
import { DEPARTMENTS } from '@/lib/departments';
import { formatNumber, humanize } from '@/lib/format';
import {
  CONFIDENCE_LABEL,
  CONFIDENCE_TONE,
  FINDING_CLASS,
  IMPACT_STATUS_LABEL,
  IMPACT_STATUS_TONE,
  OVERALL_RELIABILITY,
  RELEVANCE_LABEL,
  RELIABILITY_LABEL,
  RELIABILITY_TONE,
} from '@/lib/labels';
import type { Tone } from '@/lib/status';

/** Where a statement came from: the AI model (Gemini), or the agent's deterministic rules. */
export function SourceTag({ ai, label }: { ai: boolean; label?: string }) {
  return ai ? (
    <Badge tone="info">
      <Bot className="size-3" aria-hidden /> {label ?? 'AI-generated'}
    </Badge>
  ) : (
    <Badge tone="neutral">
      <Cpu className="size-3" aria-hidden /> {label ?? 'Rule-based'}
    </Badge>
  );
}

export function SubHeading({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">{children}</h4>
      {aside}
    </div>
  );
}

// ------------------------------------------------------------------ cascading impacts

function ImpactNode({ impact }: { impact: CascadeImpact }) {
  const name = impact.entity?.name ?? impact.explanation;
  const simulated = impact.entity?.simulated;
  return (
    <li className={`rounded-md border bg-white p-2.5 text-xs shadow-xs ${impact.status === 'CONFIRMED' ? 'border-red-300' : 'border-slate-200'} ${impact.status === 'UNKNOWN' || impact.status === 'UNVERIFIED' ? 'border-dashed' : ''}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={IMPACT_STATUS_TONE[impact.status]}>{IMPACT_STATUS_LABEL[impact.status]}</Badge>
        {simulated ? <Badge tone="danger">Simulated data</Badge> : null}
        {impact.department ? <span className="text-slate-500">{humanize(impact.department)}</span> : null}
      </div>
      <p className="mt-1.5 font-medium text-slate-900">{name}</p>
      {impact.entity ? <p className="mt-0.5 text-slate-600">{impact.explanation}</p> : null}
      <p className="mt-1 text-slate-500">
        {humanize(impact.relationship ?? impact.source)} · basis {humanize(impact.basis)}
        {impact.distance_meters != null ? ` · ${formatNumber(Math.round(impact.distance_meters))} m` : ''}
      </p>
      {impact.path.length > 1 ? (
        <p className="mt-1 break-words font-mono text-[10px] text-slate-500" title="Dependency path">
          {impact.path.join(' → ')}
        </p>
      ) : null}
      {impact.verification_action ? <p className="mt-1 text-amber-800">Verify: {impact.verification_action}</p> : null}
    </li>
  );
}

/** The cascading impact chain, by order: direct impacts, then their consequences. */
export function CascadeFlow({ analysis }: { analysis: AnalysisResponse }) {
  const impacts = [...analysis.confirmed_impacts, ...analysis.potential_impacts, ...analysis.unverified_impacts, ...analysis.unknown_impacts];
  if (impacts.length === 0) {
    return (
      <EmptyState title="No cascading impacts identified">
        The analysis found none in the infrastructure, dependency and rule data available to it. That is not a confirmation that there
        are none.
      </EmptyState>
    );
  }
  const orders = [...new Set(impacts.map((i) => i.order))].sort((a, b) => a - b);
  return (
    <div>
      <div className="flex gap-2 overflow-x-auto pb-2" role="list" aria-label="Cascading impact stages">
        <div role="listitem" className="flex shrink-0 items-start gap-2">
          <div className="w-44 rounded-md border-2 border-brand-700 bg-brand-50 p-2.5 text-xs">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-brand-700">Incident</p>
            <p className="mt-1 font-medium text-slate-900">{analysis.incident_number}</p>
            <p className="text-slate-600">{humanize(analysis.detected_category)}</p>
          </div>
          <ArrowRight className="mt-6 size-4 shrink-0 text-slate-400" aria-hidden />
        </div>
        {orders.map((order, index) => (
          <div key={order} role="listitem" className="flex shrink-0 items-start gap-2">
            <div className="w-60">
              <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {order === 1 ? 'Direct impacts' : `Order ${order} · knock-on`}
              </p>
              <ul className="space-y-2">
                {impacts
                  .filter((i) => i.order === order)
                  .map((impact) => (
                    <ImpactNode key={impact.impact_id} impact={impact} />
                  ))}
              </ul>
            </div>
            {index < orders.length - 1 ? <ArrowRight className="mt-6 size-4 shrink-0 text-slate-400" aria-hidden /> : null}
          </div>
        ))}
      </div>
      <p className="mt-1 text-xs text-slate-500">
        Only <strong className="font-medium">Confirmed</strong> means the impact is established. Potential, unverified and unknown impacts
        (dashed) are candidates for checking on site.
      </p>
    </div>
  );
}

// ------------------------------------------------------------------ departments

const RELEVANCE_TONE: Record<string, Tone> = {
  PRIMARY: 'info',
  LINKED_BY_DEPENDENCY: 'danger',
  POTENTIALLY_AFFECTED: 'warning',
  NEARBY_ONLY: 'neutral',
  UNDETERMINED: 'muted',
  NOT_INDICATED: 'muted',
};

/**
 * One card per department the analysis concerns. With a cross-department analysis, each card
 * separates confirmed dependencies, potential impacts and mere proximity. Departments the
 * evidence does not indicate are left out.
 */
export function DepartmentImpactCards({ coordination, analysis, decision }: { coordination: CoordinationOut | null; analysis: AnalysisResponse | null; decision: DecisionResponse | null }) {
  if (coordination) {
    const relevant = coordination.departments.filter((d) => d.is_primary || d.relevance !== 'NOT_INDICATED');
    return (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {relevant.map((d) => (
          <article key={d.department} className="rounded-md border border-slate-200 p-3">
            <header className="flex items-center gap-2">
              <DepartmentIcon code={d.department} className="size-4 text-slate-500" />
              <h5 className="text-sm font-semibold text-slate-900">{d.name}</h5>
            </header>
            <div className="mt-2">
              <Badge tone={RELEVANCE_TONE[d.relevance]}>{RELEVANCE_LABEL[d.relevance]}</Badge>
            </div>
            <p className="mt-2 text-xs text-slate-600">{d.reason}</p>
            <dl className="mt-3 grid grid-cols-2 gap-1.5 text-[11px]">
              {(['VERIFIED_DEPENDENCY', 'POSSIBLE_IMPACT', 'SPATIAL_PROXIMITY', 'UNKNOWN'] as const).map((key) => (
                <div key={key} className="flex items-center justify-between rounded bg-slate-50 px-2 py-1">
                  <dt className="text-slate-600">{FINDING_CLASS[key].label}</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">{d.counts[key]}</dd>
                </div>
              ))}
            </dl>
            {d.data_coverage.simulated_assets > 0 ? (
              <p className="mt-2 text-[11px] text-red-700">{d.data_coverage.simulated_assets} of the assets considered are simulated.</p>
            ) : null}
          </article>
        ))}
      </div>
    );
  }

  // Without a cross-department analysis: the departments named by the analysis and the decision.
  const codes = new Set<string>([...(analysis?.affected_departments.map((d) => d.department) ?? []), ...(decision?.involved_departments.map((d) => d.department) ?? [])]);
  if (analysis) codes.add(analysis.primary_department);
  const known = DEPARTMENTS.filter((d) => codes.has(d.code));
  if (known.length === 0) return <EmptyState title="No departments identified yet">Run the analysis to see which departments the incident concerns.</EmptyState>;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {known.map((d) => {
        const affected = analysis?.affected_departments.find((a) => a.department === d.code);
        const involved = decision?.involved_departments.find((a) => a.department === d.code);
        return (
          <article key={d.code} className="rounded-md border border-slate-200 p-3">
            <header className="flex items-center gap-2">
              <DepartmentIcon code={d.code as DepartmentCode} className="size-4 text-slate-500" />
              <h5 className="text-sm font-semibold text-slate-900">{d.name}</h5>
            </header>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {analysis?.primary_department === d.code ? <Badge tone="info">Primary department</Badge> : null}
              {affected ? <Badge tone={IMPACT_STATUS_TONE[affected.status]}>{IMPACT_STATUS_LABEL[affected.status]} impact</Badge> : null}
              {involved ? <Badge tone="neutral">{humanize(involved.role)}</Badge> : null}
            </div>
            {involved?.reason ? <p className="mt-2 text-xs text-slate-600">{involved.reason}</p> : null}
          </article>
        );
      })}
    </div>
  );
}

/** Critical facilities near the incident, from the cross-department analysis. */
export function CriticalFacilities({ coordination }: { coordination: CoordinationOut }) {
  if (!coordination.critical_facilities.length)
    return <p className="text-sm text-slate-500">No critical or sensitive facility was found within the search radius in the mapped data.</p>;
  return (
    <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
      {coordination.critical_facilities.map((f) => (
        <li key={f.finding_id} className="flex items-center gap-3 px-3 py-2 text-sm">
          {f.category === 'HOSPITAL' ? <Hospital className="size-4 text-pink-700" aria-hidden /> : <Building2 className="size-4 text-slate-500" aria-hidden />}
          <span className="min-w-0 flex-1">
            <span className="font-medium text-slate-900">{f.name}</span>
            <span className="text-xs text-slate-500"> · {humanize(f.category)}</span>
          </span>
          {f.distance_meters != null ? <span className="text-xs tabular-nums text-slate-600">{formatNumber(Math.round(f.distance_meters))} m</span> : null}
          {f.critical ? <Badge tone="danger">Critical</Badge> : f.sensitive ? <Badge tone="warning">Sensitive</Badge> : null}
          {f.simulated ? <Badge tone="danger">Simulated</Badge> : <span className="text-[11px] text-slate-500">{f.data_source}</span>}
        </li>
      ))}
    </ul>
  );
}

/** Findings grouped by what they rest on, so a confirmed dependency never looks like proximity. */
export function FindingGroups({ coordination }: { coordination: CoordinationOut }) {
  return (
    <div className="space-y-3">
      {(['VERIFIED_DEPENDENCY', 'POSSIBLE_IMPACT', 'SPATIAL_PROXIMITY', 'UNKNOWN'] as const).map((cls) => {
        const findings = coordination.findings.filter((f) => f.finding_class === cls);
        const meta = FINDING_CLASS[cls];
        return (
          <details key={cls} className="group rounded-md border border-slate-200" open={cls === 'VERIFIED_DEPENDENCY' && findings.length > 0}>
            <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm">
              {cls === 'VERIFIED_DEPENDENCY' ? <Link2 className="size-4 text-red-700" aria-hidden /> : cls === 'SPATIAL_PROXIMITY' ? <MapPin className="size-4 text-sky-700" aria-hidden /> : <HelpCircle className="size-4 text-slate-500" aria-hidden />}
              <Badge tone={meta.tone}>{meta.label}</Badge>
              <span className="font-semibold tabular-nums text-slate-900">{findings.length}</span>
              <span className="min-w-0 flex-1 truncate text-xs text-slate-500">{meta.meaning}</span>
            </summary>
            {findings.length ? (
              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {findings.map((f) => (
                  <li key={f.finding_id} className="px-3 py-2 text-xs">
                    <p className="text-slate-800">{f.statement}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-1.5 text-slate-500">
                      {f.departments.map((d) => (
                        <span key={d}>{humanize(d)}</span>
                      ))}
                      <Badge tone={f.data_basis === 'REAL' ? 'neutral' : f.data_basis === 'NONE' ? 'muted' : 'danger'}>{f.data_basis === 'REAL' ? 'Real data' : f.data_basis === 'NONE' ? 'No data' : `${humanize(f.data_basis)} data`}</Badge>
                      {f.connection_established ? <Badge tone="danger">Connection established</Badge> : null}
                      {f.unknown_reason ? <span>Unknown because: {humanize(f.unknown_reason)}</span> : null}
                    </p>
                    {f.evidence.length ? (
                      <ul className="mt-1 list-disc pl-4 text-slate-500">
                        {f.evidence.map((e, i) => (
                          <li key={i}>{e.detail}</li>
                        ))}
                      </ul>
                    ) : null}
                    {f.verification_action ? <p className="mt-1 text-amber-800">Verify: {f.verification_action}</p> : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </details>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------ priority factors

const FACTOR_STATUS: Record<PriorityFactor['status'], [string, Tone]> = { KNOWN: ['Known', 'success'], PARTIAL: ['Partial', 'warning'], UNKNOWN: ['Unknown', 'muted'] };

/**
 * Each factor's points out of its maximum. The hatched part is what an unknown factor could add
 * (`upper_points`): missing evidence is shown as uncertainty, never as zero risk.
 */
export function FactorBars({ factors }: { factors: PriorityFactor[] }) {
  return (
    <ul className="space-y-2.5">
      {factors.map((f) => {
        const max = f.max_points || 1;
        const got = (f.points / max) * 100;
        const upper = (Math.max(f.upper_points - f.points, 0) / max) * 100;
        return (
          <li key={f.factor}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-xs">
              <span className="font-medium text-slate-800">{f.label}</span>
              <span className="flex items-center gap-2 tabular-nums text-slate-600">
                <Badge tone={FACTOR_STATUS[f.status][1]}>{FACTOR_STATUS[f.status][0]}</Badge>
                {formatNumber(Math.round(f.points * 10) / 10)} / {formatNumber(f.max_points)} pts
              </span>
            </div>
            <div className="mt-1 flex h-2 overflow-hidden rounded-full bg-slate-100" role="img" aria-label={`${f.label}: ${f.points} of ${f.max_points} points${upper ? `, up to ${f.upper_points} if the unknown part applies` : ''}`}>
              <span className="h-full bg-brand-600" style={{ width: `${got}%` }} />
              {upper > 0 ? <span className="h-full bg-[repeating-linear-gradient(135deg,#cbd5e1_0_3px,transparent_3px_6px)]" style={{ width: `${upper}%` }} /> : null}
            </div>
            <p className="mt-1 text-xs text-slate-500">{f.status === 'UNKNOWN' && f.unknown_reason ? `Unknown: ${f.unknown_reason}` : f.explanation}</p>
          </li>
        );
      })}
    </ul>
  );
}

// ------------------------------------------------------------------ evidence and uncertainty

export function EvidenceList({ items }: { items: (DecisionEvidence | { type: string; source: string | null; detail: string })[] }) {
  if (!items.length) return <p className="text-sm text-slate-500">The server recorded no supporting evidence.</p>;
  return (
    <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
      {items.map((e, i) => {
        const simulated = 'simulated' in e && e.simulated;
        const reliability = 'reliability_status' in e ? e.reliability_status : null;
        return (
          <li key={i} className="flex items-start gap-3 px-3 py-2 text-xs">
            <Database className="mt-0.5 size-3.5 shrink-0 text-slate-400" aria-hidden />
            <span className="min-w-0 flex-1 text-slate-700">{e.detail}</span>
            <span className="flex shrink-0 flex-wrap justify-end gap-1">
              <Badge tone="neutral">{humanize(e.type)}</Badge>
              {simulated ? <Badge tone="danger">Simulated</Badge> : null}
              {reliability && reliability in RELIABILITY_LABEL ? <Badge tone={RELIABILITY_TONE[reliability as keyof typeof RELIABILITY_TONE]}>{RELIABILITY_LABEL[reliability as keyof typeof RELIABILITY_LABEL]}</Badge> : null}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function MissingInformation({ items, dataIssues = [] }: { items: (DecisionMissingItem | { item: string; source: 'RULE' | 'AI' })[]; dataIssues?: DataIssue[] }) {
  if (!items.length && !dataIssues.length) return <p className="text-sm text-slate-500">The server reported no missing information.</p>;
  return (
    <ul className="space-y-1.5">
      {dataIssues.map((d, i) => (
        <li key={`issue-${i}`} className="flex items-start gap-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
          <Badge tone="warning">{humanize(d.kind)}</Badge>
          <span className="min-w-0 flex-1">
            <strong className="font-medium">{d.subject}:</strong> {d.detail}
            {d.points_at_stake ? <span className="text-amber-800"> · up to {formatNumber(d.points_at_stake)} priority points at stake</span> : null}
          </span>
        </li>
      ))}
      {items.map((m, i) => (
        <li key={`missing-${i}`} className="flex items-start gap-2 rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-700">
          {'kind' in m ? <Badge tone="neutral">{humanize(m.kind)}</Badge> : null}
          <span className="min-w-0 flex-1">{m.item}</span>
          <SourceTag ai={m.source === 'AI'} label={m.source === 'AI' ? 'AI' : 'Rule'} />
        </li>
      ))}
    </ul>
  );
}

export function ReliabilityPanel({ reliability, confidence }: { reliability: DataReliability | null; confidence: { level: keyof typeof CONFIDENCE_LABEL; reasons: string[] } | null }) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <div className="rounded-md border border-slate-200 p-3">
        <p className="text-xs font-medium text-slate-500">Data reliability</p>
        {reliability ? (
          <>
            <div className="mt-1.5">
              <Badge tone={OVERALL_RELIABILITY[reliability.overall][1]} dot>
                {OVERALL_RELIABILITY[reliability.overall][0]}
              </Badge>
            </div>
            <p className="mt-2 text-xs text-slate-600">{reliability.explanation}</p>
            {Object.keys(reliability.records_by_reliability).length ? (
              <dl className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                {Object.entries(reliability.records_by_reliability).map(([status, n]) => (
                  <div key={status} className="rounded bg-slate-50 px-2 py-0.5">
                    <dt className="inline text-slate-500">{humanize(status)}: </dt>
                    <dd className="inline font-semibold tabular-nums text-slate-800">{n}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {reliability.simulated_records.length ? <p className="mt-2 text-[11px] text-red-700">Simulated records used: {reliability.simulated_records.join(', ')}</p> : null}
          </>
        ) : (
          <p className="mt-1.5 text-xs text-slate-500">Available once the central agent has made a decision for this incident.</p>
        )}
      </div>
      <div className="rounded-md border border-slate-200 p-3">
        <p className="text-xs font-medium text-slate-500">Confidence of the analysis</p>
        {confidence ? (
          <>
            <div className="mt-1.5">
              <Badge tone={CONFIDENCE_TONE[confidence.level]} dot>
                {CONFIDENCE_LABEL[confidence.level]}
              </Badge>
            </div>
            <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-slate-600">
              {confidence.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </>
        ) : (
          <p className="mt-1.5 text-xs text-slate-500">Not analysed yet.</p>
        )}
      </div>
    </div>
  );
}
