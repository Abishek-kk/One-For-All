import { Siren } from 'lucide-react';

import type { MultiIncidentItem, PlanSummary, PriorityEntry } from '@/api/aiTypes';
import type { PriorityLevel } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE } from '@/lib/status';

export function PriorityBadge({ level, prefix }: { level: PriorityLevel; prefix?: string }) {
  return (
    <Badge tone={SEVERITY_TONE[level]} dot>
      {prefix ? `${prefix} ` : ''}
      {SEVERITY_LABEL[level]}
    </Badge>
  );
}

/** The central agent's recommended level (or the administrator's override, labelled as such). */
export function AiPriorityCell({ entry, loaded, truncated = false }: { entry: PriorityEntry | undefined; loaded: boolean; truncated?: boolean }) {
  if (!loaded) return <span className="text-xs text-slate-400">…</span>;
  if (!entry && truncated) return <span className="text-xs text-slate-500" title="Only the first 200 ranks are loaded here">See AI priority page</span>;
  if (!entry) return <span className="text-xs text-slate-500" title="Not in the latest prioritisation run (resolved, or reported after the run)">Not prioritised</span>;
  const effective = entry.effective_level ?? entry.priority_level;
  return (
    <span className="flex flex-col items-start gap-1">
      <PriorityBadge level={effective} />
      {entry.override ? <span className="text-[11px] text-slate-500">Overridden · AI: {SEVERITY_LABEL[entry.priority_level]}</span> : null}
      {entry.escalation?.escalate ? (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-red-700">
          <Siren className="size-3" aria-hidden /> {entry.escalation.level === 'EMERGENCY' ? 'Emergency' : 'Urgent'} escalation
        </span>
      ) : null}
    </span>
  );
}

const REVIEW: Record<string, [string, 'success' | 'warning' | 'danger' | 'info']> = {
  PENDING_REVIEW: ['Analysis awaiting review', 'warning'],
  ACCEPTED: ['Analysis accepted', 'success'],
  CORRECTED: ['Analysis corrected', 'info'],
  REJECTED: ['Analysis rejected', 'danger'],
};

/** The administrator's decision: the action plan's status when there is one, else the analysis review. */
export function DecisionCell({ plan, item, truncated = false }: { plan: PlanSummary | undefined; item?: MultiIncidentItem; truncated?: boolean }) {
  if (plan) return <Badge tone={PLAN_STATUS_TONE[plan.status]}>Plan: {PLAN_STATUS_LABEL[plan.status]}</Badge>;
  const review = item?.analysis?.review_status;
  if (review && REVIEW[review]) return <Badge tone={REVIEW[review][1]}>{REVIEW[review][0]}</Badge>;
  if (truncated) return <span className="text-xs text-slate-500" title="Only the 200 most recently changed plans are loaded here">Open the record</span>;
  return <span className="text-xs text-slate-500">No decision yet</span>;
}

export function Coordinates({ latitude, longitude }: { latitude: number | null | undefined; longitude: number | null | undefined }) {
  if (latitude == null || longitude == null) return <span className="text-xs text-slate-400">No GPS</span>;
  return (
    <span className="whitespace-nowrap font-mono text-[11px] text-slate-600" title={`${latitude}, ${longitude}`}>
      {latitude.toFixed(5)}, {longitude.toFixed(5)}
    </span>
  );
}
