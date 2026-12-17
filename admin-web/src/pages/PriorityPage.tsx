import { ChevronDown, ChevronRight, GitCompare, Play, Siren, X } from 'lucide-react';
import { Fragment, useState } from 'react';
import { Link } from 'react-router-dom';

import type { EscalationOut, PriorityEntry, PriorityFactor, PriorityFactorKey } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import type { PriorityLevel } from '@/api/types';
import { useSession } from '@/auth/useAuth';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { FactorBars } from '@/components/ai/AiBlocks';
import { AcknowledgeDialog, ClearOverrideDialog, OverrideDialog } from '@/components/priority/PriorityDialogs';
import { PriorityBadge } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Bullets, Notice, PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { useEmergencies, useLatestRun, useServerAction } from '@/data/live';
import { formatDateTime, formatNumber, formatRelative, humanize } from '@/lib/format';
import { actorLabel, CONFIDENCE_LABEL, CONFIDENCE_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE } from '@/lib/status';

const PAGE_SIZE = 25;
const LEVELS: PriorityLevel[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
const COLUMNS: [PriorityFactorKey, string][] = [
  ['human_safety', 'Safety risk'],
  ['affected_population', 'Affected population'],
  ['critical_facilities', 'Critical facilities'],
  ['cross_department', 'Cross-department'],
];

function FactorCell({ factor }: { factor: PriorityFactor | undefined }) {
  if (!factor) return <span className="text-xs text-slate-400">—</span>;
  if (factor.status === 'UNKNOWN')
    return (
      <span className="text-xs text-slate-500" title={factor.unknown_reason ?? factor.explanation}>
        Unknown{factor.upper_points > 0 ? ` (up to ${formatNumber(factor.upper_points)} pts)` : ''}
      </span>
    );
  return (
    <span className="text-xs tabular-nums text-slate-700" title={factor.explanation}>
      {formatNumber(Math.round(factor.points * 10) / 10)}/{formatNumber(factor.max_points)} pts
      {factor.status === 'PARTIAL' ? <span className="text-amber-700"> · partial</span> : null}
    </span>
  );
}

const factorOf = (entry: PriorityEntry, key: PriorityFactorKey) => entry.factors.find((f) => f.factor === key);

function EmergencyPanel() {
  const query = useEmergencies(['OPEN']);
  const [ack, setAck] = useState<{ escalation: EscalationOut; reference: string } | null>(null);
  return (
    <Panel
      title="Emergency escalations awaiting acknowledgement"
      description="Raised by deterministic safety rules (no AI decides this). They stay here until an administrator acknowledges them, whatever the ranking below."
      className="border-red-200"
    >
      {query.isPending ? (
        <SkeletonRows rows={2} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} compact />
      ) : query.data.items.length === 0 ? (
        <EmptyState title="No open escalations" icon={<Siren className="size-5" />}>
          No incident in your scope currently meets an escalation rule without acknowledgement.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-slate-100">
          {query.data.items.map(({ incident, escalation, override }) => (
            <li key={escalation.escalation_id} className="flex flex-wrap items-start gap-3 px-4 py-3">
              <Siren className={`mt-0.5 size-5 shrink-0 ${escalation.level === 'EMERGENCY' ? 'text-red-700' : 'text-amber-600'}`} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2">
                  <Badge tone={escalation.level === 'EMERGENCY' ? 'danger' : 'warning'}>{escalation.level === 'EMERGENCY' ? 'Emergency · human safety' : 'Urgent'}</Badge>
                  <Link to={`/records/incidents/${incident.incident_id}`} className="text-sm font-medium text-slate-900 hover:underline">
                    {incident.title}
                  </Link>
                  <Reference value={incident.incident_number} />
                </p>
                <p className="mt-1 text-xs text-slate-600">{escalation.rules.map((r) => r.reason).join(' ')}</p>
                <p className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-slate-500">
                  <DepartmentLabel code={incident.department} />
                  <span>Raised {formatRelative(escalation.created_at)}</span>
                  <span>Priority at escalation: {SEVERITY_LABEL[escalation.priority_level]}</span>
                  {override ? <span>Overridden to {SEVERITY_LABEL[override.priority_level]} (the escalation stays open)</span> : null}
                  {escalation.evidence_hidden ? <span>{escalation.evidence_note}</span> : null}
                </p>
              </div>
              <Button onClick={() => setAck({ escalation, reference: incident.incident_number })}>Acknowledge</Button>
            </li>
          ))}
        </ul>
      )}
      <AcknowledgeDialog escalation={ack?.escalation ?? null} reference={ack?.reference ?? ''} onClose={() => setAck(null)} />
    </Panel>
  );
}

/** Two or three incidents side by side: every factor's points, and each one's ranking reason. */
function Comparison({ entries, onClear }: { entries: PriorityEntry[]; onClear: () => void }) {
  const keys = entries[0].factors.map((f) => f.factor);
  return (
    <Panel
      title="Priority comparison"
      description="Factor points from the latest prioritisation. The higher-ranked incident leads on the factors marked ▲."
      actions={
        <Button variant="ghost" onClick={onClear}>
          <X className="size-4" aria-hidden /> Close
        </Button>
      }
    >
      <div className="overflow-x-auto p-4">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th scope="col" className="pb-2 font-medium">Factor</th>
              {entries.map((e) => (
                <th key={e.incident.incident_id} scope="col" className="pb-2 font-medium">
                  <span className="block text-slate-900">
                    #{e.rank} {e.incident.title}
                  </span>
                  <span className="mt-1 inline-flex">
                    <PriorityBadge level={e.effective_level ?? e.priority_level} />
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {keys.map((key) => {
              const values = entries.map((e) => factorOf(e, key));
              const best = Math.max(...values.map((v) => v?.points ?? 0));
              return (
                <tr key={key}>
                  <th scope="row" className="py-2 pr-3 text-left text-xs font-medium text-slate-600">{values[0]?.label ?? humanize(key)}</th>
                  {values.map((v, i) => (
                    <td key={i} className="py-2 pr-3">
                      <FactorCell factor={v} />
                      {v && v.points === best && best > 0 && values.filter((x) => x?.points === best).length < values.length ? <span className="ml-1 text-xs text-brand-700" aria-label="highest">▲</span> : null}
                    </td>
                  ))}
                </tr>
              );
            })}
            <tr>
              <th scope="row" className="py-2 pr-3 text-left text-xs font-medium text-slate-600">Score (relative)</th>
              {entries.map((e) => (
                <td key={e.incident.incident_id} className="py-2 pr-3 text-xs tabular-nums text-slate-900">
                  {Math.round(e.score)} <span className="text-slate-500">(up to {Math.round(e.score_upper)} if unknowns apply)</span>
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row" className="py-2 pr-3 text-left text-xs font-medium text-slate-600">Data reliability</th>
              {entries.map((e) => (
                <td key={e.incident.incident_id} className="py-2 pr-3">
                  <Badge tone={CONFIDENCE_TONE[e.confidence.level]}>{CONFIDENCE_LABEL[e.confidence.level]}</Badge>
                </td>
              ))}
            </tr>
            <tr className="align-top">
              <th scope="row" className="py-2 pr-3 text-left text-xs font-medium text-slate-600">Why this rank</th>
              {entries.map((e) => (
                <td key={e.incident.incident_id} className="py-2 pr-3 text-xs text-slate-700">
                  {e.ranking_reason}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
        <p className="mt-3 text-xs text-slate-500">
          A lower rank orders work; it never means an incident is safe to delay. Escalated incidents stay on the escalation list above.
        </p>
      </div>
    </Panel>
  );
}

export function PriorityPage() {
  const { user } = useSession();
  const [level, setLevel] = useState<PriorityLevel | ''>('');
  const [needsAssessment, setNeedsAssessment] = useState(false);
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [compare, setCompare] = useState<PriorityEntry[]>([]);
  const [override, setOverride] = useState<PriorityEntry | null>(null);
  const [clearing, setClearing] = useState<PriorityEntry | null>(null);
  const run = useLatestRun({ level: level ? [level] : undefined, needs_assessment: needsAssessment || undefined, limit: PAGE_SIZE, offset });
  const rerun = useServerAction(() => serverApi.runPrioritisation(), () => setOffset(0));

  const toggleCompare = (entry: PriorityEntry) =>
    setCompare((current) =>
      current.some((e) => e.incident.incident_id === entry.incident.incident_id)
        ? current.filter((e) => e.incident.incident_id !== entry.incident.incident_id)
        : [...current, entry].slice(-3).sort((a, b) => a.rank - b.rank),
    );

  const data = run.data;

  return (
    <div className="mx-auto max-w-[1600px] space-y-4">
      <PageHeader
        title="AI priority management"
        description={
          data
            ? `Latest ranking by the central agent ${formatRelative(data.generated_at)} (${formatDateTime(data.generated_at)}) · ${formatNumber(data.incident_count)} open incidents · requested by ${actorLabel(data.requested_by, user.id)}`
            : 'The central agent ranks every open incident in your scope together.'
        }
        actions={
          <Button variant="primary" onClick={() => rerun.mutate(undefined)} disabled={rerun.isPending}>
            {rerun.isPending ? <Spinner /> : <Play className="size-4" aria-hidden />} {rerun.isPending ? 'Prioritising…' : 'Run prioritisation now'}
          </Button>
        }
      />
      {rerun.isError ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{(rerun.error as Error).message}</p> : null}

      <EmergencyPanel />

      {compare.length >= 2 ? <Comparison entries={compare} onClear={() => setCompare([])} /> : null}

      <Panel
        title="Ranked incidents"
        description={data ? data.score_note : undefined}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Filter by priority level" className="flex rounded-md bg-slate-100 p-0.5">
              {(['', ...LEVELS] as const).map((l) => (
                <button
                  key={l || 'all'}
                  aria-pressed={level === l}
                  onClick={() => {
                    setLevel(l);
                    setOffset(0);
                  }}
                  className={`rounded px-2.5 py-1 text-xs font-medium ${level === l ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'}`}
                >
                  {l ? `${SEVERITY_LABEL[l]}${data?.level_counts[l] !== undefined ? ` (${data.level_counts[l]})` : ''}` : 'All'}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-1.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={needsAssessment}
                onChange={(e) => {
                  setNeedsAssessment(e.target.checked);
                  setOffset(0);
                }}
              />
              Needs assessment only
            </label>
          </div>
        }
      >
        {run.isPending ? (
          <SkeletonRows rows={8} />
        ) : run.isError ? (
          <ErrorState error={run.error} onRetry={() => run.refetch()} />
        ) : !data ? (
          <EmptyState title="No prioritisation has been run yet">Run one to rank every open incident in your scope with its factors and reasoning.</EmptyState>
        ) : data.items.length === 0 ? (
          <EmptyState title="No incidents at this level" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1280px] text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                  <th scope="col" className="w-8 px-2 py-2"><span className="sr-only">Details</span></th>
                  <th scope="col" className="px-2 py-2 font-medium">Rank</th>
                  <th scope="col" className="px-3 py-2 font-medium">Incident</th>
                  <th scope="col" className="px-3 py-2 font-medium">Department</th>
                  <th scope="col" className="px-3 py-2 font-medium">Severity</th>
                  {COLUMNS.map(([, label]) => (
                    <th key={label} scope="col" className="px-3 py-2 font-medium">{label}</th>
                  ))}
                  <th scope="col" className="px-3 py-2 font-medium">Data reliability</th>
                  <th scope="col" className="px-3 py-2 font-medium">Recommended priority</th>
                  <th scope="col" className="px-3 py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((entry) => {
                  const id = entry.incident.incident_id;
                  const open = expanded === id;
                  const effective = entry.effective_level ?? entry.priority_level;
                  const comparing = compare.some((e) => e.incident.incident_id === id);
                  return (
                    <Fragment key={id}>
                      <tr className="align-top hover:bg-slate-50/70">
                        <td className="px-2 py-2.5">
                          <button onClick={() => setExpanded(open ? null : id)} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the reasoning for ${entry.incident.incident_number}`} className="rounded p-0.5 text-slate-500 hover:bg-slate-100">
                            {open ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
                          </button>
                        </td>
                        <td className="px-2 py-2.5 text-sm font-semibold tabular-nums text-slate-900">{entry.rank}</td>
                        <td className="max-w-[18rem] px-3 py-2.5">
                          <Link to={`/records/incidents/${id}`} className="font-medium text-slate-900 hover:underline">
                            {entry.incident.title}
                          </Link>
                          <p className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <Reference value={entry.incident.incident_number} />
                            {entry.escalation?.escalate ? <Badge tone="danger"><Siren className="size-3" aria-hidden /> {humanize(entry.escalation.level ?? 'URGENT')}</Badge> : null}
                            {entry.needs_assessment ? <Badge tone="warning">Needs assessment</Badge> : null}
                          </p>
                          <p className="mt-1 line-clamp-2 text-xs text-slate-500">{entry.ranking_reason}</p>
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5"><DepartmentLabel code={entry.incident.department} /></td>
                        <td className="px-3 py-2.5"><Badge tone={SEVERITY_TONE[entry.incident.severity]}>{SEVERITY_LABEL[entry.incident.severity]}</Badge></td>
                        {COLUMNS.map(([key]) => (
                          <td key={key} className="px-3 py-2.5"><FactorCell factor={factorOf(entry, key)} /></td>
                        ))}
                        <td className="px-3 py-2.5"><Badge tone={CONFIDENCE_TONE[entry.confidence.level]}>{CONFIDENCE_LABEL[entry.confidence.level]}</Badge></td>
                        <td className="px-3 py-2.5">
                          <PriorityBadge level={effective} />
                          {entry.override ? <p className="mt-1 text-[11px] text-slate-500">Override · computed {SEVERITY_LABEL[entry.priority_level]}</p> : null}
                          {entry.potential_level !== entry.priority_level ? <p className="mt-1 text-[11px] text-amber-700">Could be {SEVERITY_LABEL[entry.potential_level]}</p> : null}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-col items-start gap-1">
                            <Button className="!py-1 text-xs" onClick={() => setOverride(entry)}>Override</Button>
                            {entry.override ? <Button variant="ghost" className="!py-1 text-xs" onClick={() => setClearing(entry)}>Remove override</Button> : null}
                            <label className="flex items-center gap-1 text-xs text-slate-600">
                              <input type="checkbox" checked={comparing} onChange={() => toggleCompare(entry)} /> <GitCompare className="size-3" aria-hidden /> Compare
                            </label>
                          </div>
                        </td>
                      </tr>
                      {open ? (
                        <tr className="bg-slate-50/60">
                          <td />
                          <td colSpan={11} className="px-3 py-4">
                            <div className="grid gap-6 lg:grid-cols-2">
                              <div>
                                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Why this priority</p>
                                <Bullets items={entry.reasoning} className="mt-2 text-xs" />
                                {entry.rules_applied.some((r) => r.effect === 'RAISED') ? (
                                  <>
                                    <p className="mt-3 text-xs font-semibold uppercase tracking-wider text-slate-500">Safety rules applied</p>
                                    <Bullets items={entry.rules_applied.filter((r) => r.effect === 'RAISED').map((r) => `${humanize(r.rule_id)} → at least ${SEVERITY_LABEL[r.minimum_level]}: ${r.reason}`)} className="mt-2 text-xs" />
                                  </>
                                ) : null}
                                {entry.override ? (
                                  <p className="mt-3 text-xs text-slate-700">
                                    Override by {actorLabel(entry.override.overridden_by, user.id)} ({humanize(entry.override.overridden_by_role)}), {formatDateTime(entry.override.created_at)}: “{entry.override.reason}”
                                  </p>
                                ) : null}
                                {entry.assessment_reasons.length ? (
                                  <>
                                    <p className="mt-3 text-xs font-semibold uppercase tracking-wider text-slate-500">Needs assessment because</p>
                                    <Bullets items={entry.assessment_reasons} className="mt-2 text-xs" />
                                  </>
                                ) : null}
                                {entry.data_issues?.length ? (
                                  <>
                                    <p className="mt-3 text-xs font-semibold uppercase tracking-wider text-slate-500">Data issues</p>
                                    <Bullets items={entry.data_issues.map((d) => `${humanize(d.kind)}: ${d.subject}. ${d.detail}`)} className="mt-2 text-xs" />
                                  </>
                                ) : null}
                                {entry.possible_duplicates.length ? <p className="mt-3 text-xs text-amber-800">Possible duplicates: {entry.possible_duplicates.join(', ')}</p> : null}
                              </div>
                              <div>
                                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Factors</p>
                                <FactorBars factors={entry.factors} />
                              </div>
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {data ? <Pagination total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      </Panel>

      {data?.notes.length ? (
        <Notice title="Notes from the central agent">
          <Bullets items={data.notes} className="text-xs" />
        </Notice>
      ) : null}

      {override ? (
        <OverrideDialog
          open
          onClose={() => setOverride(null)}
          incidentId={override.incident.incident_id}
          reference={override.incident.incident_number}
          computed={override.priority_level}
          current={override.effective_level ?? override.priority_level}
        />
      ) : null}
      {clearing ? <ClearOverrideDialog open onClose={() => setClearing(null)} incidentId={clearing.incident.incident_id} reference={clearing.incident.incident_number} /> : null}
    </div>
  );
}
