import { useQuery } from '@tanstack/react-query';
import { Bot, ClipboardCheck, Cpu, FileText, History, Siren, UserCog } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import { serverApi } from '@/api/endpoints';
import { useSession } from '@/auth/useAuth';
import { Badge } from '@/components/ui/Badge';
import { inputClass } from '@/lib/forms';
import { MissingEndpoint, Notice, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useIncidentRecords } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';
import { actorLabel } from '@/lib/labels';
import { SEVERITY_LABEL } from '@/lib/status';

const AUDIT_ENDPOINTS = ['GET /audit-logs (actor, action, entity, before/after, timestamp; filterable, read-only)'];

interface AuditEvent {
  at: string;
  actor: string;
  action: string;
  detail: string;
  kind: 'submission' | 'ai' | 'priority' | 'decision' | 'plan' | 'escalation';
}

const ICONS = { submission: FileText, ai: Bot, priority: Cpu, decision: UserCog, plan: ClipboardCheck, escalation: Siren };
const KIND_LABEL = { submission: 'Worker submission', ai: 'AI recommendation', priority: 'Priority change', decision: 'Administrator decision', plan: 'Action plan', escalation: 'Escalation' };

/**
 * One incident's history, assembled read-only from the per-record histories the server offers.
 * Status changes, task assignments and progress updates are only in the server's audit log,
 * which has no read endpoint yet.
 */
function useIncidentHistory(incidentId: string) {
  const { user } = useSession();
  return useQuery({
    queryKey: ['live', user.id, 'audit', incidentId],
    enabled: Boolean(incidentId),
    queryFn: async (): Promise<AuditEvent[]> => {
      const [incident, analyses, decisions, priority, plans] = await Promise.all([
        serverApi.incident(incidentId),
        serverApi.analysisHistory(incidentId),
        serverApi.decisionHistory(incidentId),
        serverApi.priorityHistory(incidentId),
        serverApi.plans({ incident_id: incidentId, limit: 20 }),
      ]);
      const histories = await Promise.all(plans.items.map((p) => serverApi.planHistory(p.plan_id)));
      const who = (id: string | null | undefined) => actorLabel(id, user.id);
      const events: AuditEvent[] = [
        { at: incident.reported_at, actor: who(incident.reported_by), action: 'Incident reported', detail: `${incident.title} (${humanize(incident.incident_type)}, ${SEVERITY_LABEL[incident.severity]})`, kind: 'submission' },
      ];
      for (const a of analyses.items) {
        events.push({ at: a.created_at, actor: 'Central agent', action: 'AI analysis produced', detail: `${humanize(a.detected_category)} · ${humanize(a.risk_level)} risk · AI ${humanize(a.ai_status).toLowerCase()}`, kind: 'ai' });
        if (a.review.reviewed_at)
          events.push({ at: a.review.reviewed_at, actor: who(a.review.reviewed_by), action: `Analysis ${humanize(a.review.status).toLowerCase()}`, detail: [a.review.reviewed_category ? `Category corrected to ${humanize(a.review.reviewed_category)}` : '', a.review.notes ?? ''].filter(Boolean).join(' · ') || '—', kind: 'decision' });
      }
      for (const d of decisions.items)
        events.push({ at: d.generated_at, actor: 'Central agent', action: 'Coordinated recommendation', detail: `${d.summary} (${d.actions} actions)`, kind: 'ai' });
      for (const c of priority.changes)
        events.push({
          at: c.created_at,
          actor: c.change_type === 'COMPUTED' ? 'Central agent' : who(c.changed_by),
          action: c.change_type === 'COMPUTED' ? 'Priority computed' : c.change_type === 'OVERRIDE_SET' ? 'Priority overridden' : 'Priority override removed',
          detail: `${c.from_level ? SEVERITY_LABEL[c.from_level] : '—'} → ${c.to_level ? SEVERITY_LABEL[c.to_level] : '—'} · ${c.reason}`,
          kind: c.change_type === 'COMPUTED' ? 'priority' : 'decision',
        });
      for (const e of priority.escalations) {
        events.push({ at: e.created_at, actor: 'Escalation rules', action: `${humanize(e.level)} escalation raised`, detail: e.rules.map((r) => r.reason).join(' '), kind: 'escalation' });
        if (e.acknowledged_at) events.push({ at: e.acknowledged_at, actor: who(e.acknowledged_by), action: 'Escalation acknowledged', detail: e.acknowledgement_note ?? '—', kind: 'decision' });
      }
      histories.forEach((h) => {
        h.versions.forEach((v) =>
          events.push({ at: v.created_at, actor: v.change_type === 'MODIFIED' ? who(v.created_by) : 'Central agent', action: `Plan ${h.plan_number} v${v.version} ${humanize(v.change_type).toLowerCase()}`, detail: v.reason ?? v.content.title, kind: v.change_type === 'MODIFIED' ? 'decision' : 'plan' }),
        );
        h.approvals.forEach((a) => {
          if (a.reviewed_at) events.push({ at: a.reviewed_at, actor: who(a.reviewed_by), action: `Plan ${h.plan_number} ${humanize(a.decision).toLowerCase()}`, detail: a.comments ?? '—', kind: 'decision' });
          else events.push({ at: a.created_at, actor: 'System', action: `Plan ${h.plan_number} submitted for approval`, detail: '—', kind: 'plan' });
        });
      });
      return events.sort((a, b) => b.at.localeCompare(a.at));
    },
  });
}

export function AuditLogsPage() {
  const [incidentId, setIncidentId] = useState('');
  const recent = useIncidentRecords({ lifecycle: 'ALL', limit: 100, offset: 0 });
  const history = useIncidentHistory(incidentId);
  const [kind, setKind] = useState<AuditEvent['kind'] | ''>('');
  const events = (history.data ?? []).filter((e) => !kind || e.kind === kind);

  return (
    <div className="mx-auto max-w-[1200px] space-y-4">
      <PageHeader title="Audit logs" description="Who did what, and when. Read-only." />

      <MissingEndpoint feature="City-wide audit log" endpoints={AUDIT_ENDPOINTS}>
        The server writes every change to its audit log but offers no endpoint to read it. Until it does, the console shows each incident’s
        history from the record histories the server does offer: submission, AI analyses and reviews, central-agent recommendations, priority
        changes and overrides, escalations, and action-plan versions and approvals. Status changes, task assignments, progress updates and
        completion records are only in the audit log and cannot be shown yet.
      </MissingEndpoint>

      <Panel title="Incident history" description="Choose an incident to see its decision trail.">
        <div className="flex flex-wrap items-end gap-3 border-b border-slate-100 p-4">
          <div className="min-w-[20rem] flex-1">
            <label htmlFor="audit-incident" className="block text-xs font-medium text-slate-600">
              Incident (100 most recent in your scope)
            </label>
            <select id="audit-incident" className={`${inputClass} mt-1`} value={incidentId} onChange={(e) => setIncidentId(e.target.value)} disabled={recent.isPending}>
              <option value="">{recent.isPending ? 'Loading…' : 'Choose an incident…'}</option>
              {recent.data?.items.map(({ incident: i }) => (
                <option key={i.id} value={i.id}>
                  {i.incident_number} · {i.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="audit-kind" className="block text-xs font-medium text-slate-600">
              Event type
            </label>
            <select id="audit-kind" className={`${inputClass} mt-1`} value={kind} onChange={(e) => setKind(e.target.value as AuditEvent['kind'])}>
              <option value="">All</option>
              {Object.entries(KIND_LABEL).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          {incidentId ? (
            <Link to={`/records/incidents/${incidentId}`} className="pb-2 text-sm font-medium text-brand-700 hover:underline">
              Open incident
            </Link>
          ) : null}
        </div>
        {recent.isError ? <ErrorState error={recent.error} onRetry={() => recent.refetch()} compact /> : null}
        {!incidentId ? (
          <EmptyState title="No incident chosen" icon={<History className="size-5" />} />
        ) : history.isPending ? (
          <SkeletonRows rows={6} />
        ) : history.isError ? (
          <ErrorState error={history.error} onRetry={() => history.refetch()} />
        ) : events.length === 0 ? (
          <EmptyState title="No events of this type" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                  <th scope="col" className="px-4 py-2 font-medium">Time</th>
                  <th scope="col" className="px-3 py-2 font-medium">User</th>
                  <th scope="col" className="px-3 py-2 font-medium">Action</th>
                  <th scope="col" className="px-3 py-2 font-medium">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((e, index) => {
                  const Icon = ICONS[e.kind];
                  return (
                    <tr key={`${e.at}-${index}`} className="align-top">
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs text-slate-600">
                        <time dateTime={e.at}>{formatDateTime(e.at)}</time>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-700">{e.actor}</td>
                      <td className="px-3 py-2.5">
                        <span className="flex items-center gap-2">
                          <Icon className="size-4 shrink-0 text-slate-400" aria-hidden />
                          <span className="font-medium text-slate-900">{e.action}</span>
                        </span>
                        <Badge tone="muted">{KIND_LABEL[e.kind]}</Badge>
                      </td>
                      <td className="px-3 py-2.5 text-xs text-slate-600">{e.detail}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <Notice>
        Other users are shown as “User” and the start of their user ID, because the server has no endpoint to look up their names.
      </Notice>
    </div>
  );
}
