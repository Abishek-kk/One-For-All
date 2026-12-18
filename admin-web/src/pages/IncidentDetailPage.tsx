import { Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import type { IncidentStatus } from '@/api/types';
import { serverApi } from '@/api/endpoints';
import { hasPermission, useSession } from '@/auth/useAuth';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { AnalysisSection } from '@/components/incident/AnalysisSection';
import { SEVERITY_COLOR } from '@/components/map/mapStyles';
import { PriorityHistoryList } from '@/components/priority/PriorityHistoryList';
import { Coordinates } from '@/components/records/Cells';
import { CityContextPanel } from '@/components/records/CityContextPanel';
import { LocationMap, Photos, StatusDialog } from '@/components/records/RecordParts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Facts, MissingEndpoint, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { useCoordination, useIncident, useIncidentAnalysis, usePlans, usePriorityExplanation, useServerAction } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';
import { actorLabel, PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

/** The server's allowed incident status changes (backend incident_service.TRANSITIONS). It
 * enforces them anyway: this only avoids offering a change it would refuse. */
const TRANSITIONS: Partial<Record<IncidentStatus, IncidentStatus[]>> = {
  REPORTED: ['UNDER_REVIEW', 'VERIFIED', 'REJECTED'],
  UNDER_REVIEW: ['VERIFIED', 'REJECTED'],
  VERIFIED: ['IN_PROGRESS', 'RESOLVED', 'REJECTED'],
  ANALYZING: ['IN_PROGRESS', 'RESOLVED', 'REJECTED'],
  PLAN_PENDING: ['IN_PROGRESS', 'RESOLVED', 'REJECTED'],
  APPROVED: ['IN_PROGRESS', 'RESOLVED'],
  IN_PROGRESS: ['RESOLVED'],
  RESOLVED: ['CLOSED', 'IN_PROGRESS'],
  REJECTED: ['CLOSED', 'UNDER_REVIEW'],
};

export function IncidentDetailPage() {
  const { incidentId = '' } = useParams();
  const navigate = useNavigate();
  const { user } = useSession();
  const incident = useIncident(incidentId);
  const analysis = useIncidentAnalysis(incidentId);
  const coordination = useCoordination(incidentId);
  const [priorityAi, setPriorityAi] = useState(false);
  // Without AI first (no model call); the AI explanation of the same evidence only on request.
  const plainPriority = usePriorityExplanation(incidentId, false);
  const aiPriority = usePriorityExplanation(incidentId, true, priorityAi);
  const plans = usePlans({ incident_id: incidentId, limit: 20 });
  const [changingStatus, setChangingStatus] = useState(false);
  const generate = useServerAction(() => serverApi.generatePlan({ incident_id: incidentId }), (plan) => navigate(`/ai-recommendations/${plan.plan_id}`));

  if (incident.isPending) return <SkeletonRows rows={10} />;
  if (incident.isError) return <ErrorState error={incident.error} onRetry={() => incident.refetch()} />;
  const i = incident.data;
  const canReview = hasPermission(user, 'submission:review');
  const hasPendingPlan = plans.data?.items.some((p) => p.status === 'PENDING_APPROVAL');

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader
        back={{ to: '/records', label: 'All records' }}
        title={i.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Reference value={i.incident_number} />
            <Badge tone={STATUS_TONE[i.status]} dot>{STATUS_LABEL[i.status]}</Badge>
            <Badge tone={SEVERITY_TONE[i.severity]}>Reported severity: {SEVERITY_LABEL[i.severity]}</Badge>
            {i.situation ? <Badge tone={i.situation === 'ESCALATING' ? 'danger' : 'neutral'}>{humanize(i.situation)}</Badge> : null}
          </span>
        }
        actions={
          canReview ? (
            <>
              {TRANSITIONS[i.status]?.length ? <Button onClick={() => setChangingStatus(true)}>Change status</Button> : null}
              {hasPermission(user, 'action_plan:review') ? (
                <Button variant="primary" onClick={() => generate.mutate(undefined)} disabled={generate.isPending} title="The central agent builds a coordinated plan for administrator approval">
                  {generate.isPending ? <Spinner /> : <Sparkles className="size-4" aria-hidden />} {hasPendingPlan ? 'Regenerate action plan' : 'Generate action plan'}
                </Button>
              ) : null}
            </>
          ) : null
        }
      />
      {generate.isError ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{(generate.error as Error).message}</p> : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title="Incident report">
          <div className="space-y-4 p-4">
            <p className="whitespace-pre-line text-sm leading-6 text-slate-800">{i.description}</p>
            <Facts
              columns={3}
              items={[
                ['Incident type', humanize(i.incident_type)],
                ['Department', <DepartmentLabel key="d" code={i.department.code} />],
                ['Reporting worker', i.reported_by ? `${actorLabel(i.reported_by, user.id)} (ID ${i.reported_by})` : null],
                ['Submitted', formatDateTime(i.reported_at)],
                ['Last updated', formatDateTime(i.updated_at)],
                ['Resolved', i.resolved_at ? formatDateTime(i.resolved_at) : '—'],
                ['Coordinates (EPSG:4326)', <Coordinates key="c" latitude={i.latitude} longitude={i.longitude} />],
                ['Location', i.location_description],
                ['City district', i.city_reference?.district_name ?? i.city_district_id ?? '—'],
                ['Location source', i.location_source === 'CITY_BLUEPRINT' ? 'Picked on the city map' : i.location_source === 'GPS' ? 'Device GPS (legacy report)' : '—'],
                ['Coordinator priority', humanize(i.priority)],
              ]}
            />
            <MissingEndpoint feature="Reporting worker details" endpoints={['GET /users/{id} (name, employee ID, phone of another user)']}>
              The incident records only the reporter’s user ID.
            </MissingEndpoint>
          </div>
        </Panel>
        <Panel title="City map" description="Reported location on the City Blueprint, with the department's network, important places and the associated features (highlighted).">
          {i.latitude != null && i.longitude != null ? (
            <LocationMap
              latitude={i.latitude}
              longitude={i.longitude}
              color={SEVERITY_COLOR[i.severity]}
              title={i.title}
              department={i.department.code}
              associated={i.city_reference?.features ?? []}
            />
          ) : (
            <EmptyState title="No location recorded" />
          )}
        </Panel>
      </div>

      <CityContextPanel incidentId={incidentId} />

      <Panel title="Submitted photographs" description={`${i.evidence?.length ?? 0} attached to the report`}>
        <Photos evidence={i.evidence ?? []} />
      </Panel>

      <AnalysisSection
        incidentId={incidentId}
        status={analysis.data}
        statusQuery={analysis}
        coordination={coordination.data}
        priority={{ data: aiPriority.data ?? plainPriority.data, isPending: plainPriority.isPending, isFetching: aiPriority.isFetching, aiError: aiPriority.error }}
        priorityAi={priorityAi}
        onRequestAiExplanation={() => setPriorityAi(true)}
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Action plans" description="Coordinated plans the central agent generated for this incident. Each needs administrator approval.">
          {plans.isPending ? (
            <SkeletonRows rows={2} />
          ) : plans.isError ? (
            <ErrorState error={plans.error} onRetry={() => plans.refetch()} compact />
          ) : plans.data.items.length === 0 ? (
            <EmptyState title="No action plan yet">Generate one with the button at the top of the page.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {plans.data.items.map((p) => (
                <li key={p.plan_id}>
                  <Link to={`/ai-recommendations/${p.plan_id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-slate-50">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-slate-900">{p.title}</span>
                      <span className="text-xs text-slate-500">
                        <Reference value={p.plan_number} /> · version {p.version} · {p.actions} actions · {formatDateTime(p.updated_at)}
                      </span>
                    </span>
                    <Badge tone={PLAN_STATUS_TONE[p.status]}>{PLAN_STATUS_LABEL[p.status]}</Badge>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Priority history" description="Computed changes, overrides and escalations, newest first.">
          <PriorityHistoryList incidentId={incidentId} />
        </Panel>
      </div>

      <StatusDialog
        current={i.status}
        currentLabel={STATUS_LABEL[i.status]}
        options={TRANSITIONS[i.status] ?? []}
        labels={STATUS_LABEL}
        noteRequiredFor={['REJECTED']}
        open={changingStatus}
        onClose={() => setChangingStatus(false)}
        submit={(status, note) => serverApi.setIncidentStatus(incidentId, status, note)}
      />
    </div>
  );
}
