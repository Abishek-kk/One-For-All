import { Construction, FileWarning, Search, X } from 'lucide-react';
import { useMemo, type ReactNode } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { INCIDENT_CATEGORIES } from '@/api/aiTypes';
import type { DepartmentCode, IncidentStatus, PlannedWorkStatus, PriorityLevel, Severity } from '@/api/types';
import { useSession } from '@/auth/useAuth';
import { DepartmentLabel, Reference } from '@/components/dashboard/RecordCells';
import { AiPriorityCell, Coordinates, DecisionCell } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { inputClass } from '@/lib/forms';
import { Notice, PageHeader, Pagination } from '@/components/ui/Page';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useDepartments, useIncidentRecords, usePlanLookup, usePlannedWorkRecords, usePriorityLookup } from '@/data/live';
import { DEPARTMENTS } from '@/lib/departments';
import { formatDateTime, formatNumber, humanize } from '@/lib/format';
import { actorLabel } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

const PAGE_SIZE = 25;
const INCIDENT_STATUSES: IncidentStatus[] = ['REPORTED', 'UNDER_REVIEW', 'VERIFIED', 'ANALYZING', 'PLAN_PENDING', 'APPROVED', 'IN_PROGRESS', 'RESOLVED', 'REJECTED', 'CLOSED'];
const WORK_STATUSES: PlannedWorkStatus[] = ['PENDING', 'UNDER_REVIEW', 'MODIFICATION_REQUESTED', 'APPROVED', 'IN_PROGRESS', 'COMPLETED', 'REJECTED', 'CANCELLED'];
const LEVELS: PriorityLevel[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];

function Select({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode }) {
  const id = `filter-${label.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <div className="min-w-[9.5rem] flex-1 sm:flex-none">
      <label htmlFor={id} className="block text-[11px] font-medium uppercase tracking-wider text-slate-500">
        {label}
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={`${inputClass} mt-1 !py-1.5`}>
        {children}
      </select>
    </div>
  );
}

function DateInput({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const id = `filter-${label.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <div className="min-w-[9rem] flex-1 sm:flex-none">
      <label htmlFor={id} className="block text-[11px] font-medium uppercase tracking-wider text-slate-500">
        {label}
      </label>
      <input id={id} type="date" value={value} onChange={(e) => onChange(e.target.value)} className={`${inputClass} mt-1 !py-1.5`} />
    </div>
  );
}

function matches(text: string, ...fields: (string | null | undefined)[]) {
  const needle = text.trim().toLowerCase();
  return !needle || fields.some((f) => f?.toLowerCase().includes(needle));
}

export function RecordsPage() {
  const [params, setParams] = useSearchParams();
  const kind = params.get('kind') === 'planned' ? 'planned' : 'incidents';
  const get = (key: string) => params.get(key) ?? '';
  const offset = Number(params.get('offset') ?? 0) || 0;

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!('offset' in changes)) next.delete('offset');
    setParams(next, { replace: true });
  };

  return (
    <div className="mx-auto max-w-[1600px] space-y-4">
      <PageHeader
        title="All records"
        description="Incident reports and planned-work requests submitted from the mobile app, within your access scope."
      />

      <div role="tablist" aria-label="Record type" className="inline-flex rounded-md bg-slate-100 p-1">
        {(
          [
            ['incidents', 'Incidents', FileWarning],
            ['planned', 'Planned work', Construction],
          ] as const
        ).map(([key, label, Icon]) => (
          <button
            key={key}
            role="tab"
            aria-selected={kind === key}
            onClick={() => setParams(key === 'planned' ? { kind: 'planned' } : {}, { replace: true })}
            className={`inline-flex items-center gap-2 rounded px-3 py-1.5 text-sm font-medium ${kind === key ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}
          >
            <Icon className="size-4" aria-hidden /> {label}
          </button>
        ))}
      </div>

      {kind === 'incidents' ? <IncidentRecords get={get} update={update} offset={offset} /> : <PlannedRecords get={get} update={update} offset={offset} />}
    </div>
  );
}

type FilterProps = { get: (key: string) => string; update: (changes: Record<string, string>) => void; offset: number };

function Toolbar({ get, update, children, searchHint }: Omit<FilterProps, 'offset'> & { children: ReactNode; searchHint: string }) {
  const active = ['q', 'department', 'status', 'severity', 'type', 'priority', 'from', 'to'].some((k) => get(k));
  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[16rem] flex-[2]">
          <label htmlFor="records-search" className="block text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Search
          </label>
          <div className="relative mt-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input
              id="records-search"
              type="search"
              value={get('q')}
              onChange={(e) => update({ q: e.target.value })}
              placeholder="ID, title, description, location"
              className={`${inputClass} !py-1.5 pl-8`}
              aria-describedby="records-search-hint"
            />
          </div>
        </div>
        {children}
        {active ? (
          <Button variant="ghost" onClick={() => update({ q: '', department: '', status: '', severity: '', type: '', priority: '', from: '', to: '' })}>
            <X className="size-4" aria-hidden /> Clear
          </Button>
        ) : null}
      </div>
      <p id="records-search-hint" className="text-xs text-slate-500">
        {searchHint}
      </p>
    </div>
  );
}

function IncidentRecords({ get, update, offset }: FilterProps) {
  const navigate = useNavigate();
  const { user } = useSession();
  const query = useIncidentRecords({
    lifecycle: 'ALL',
    department: get('department') ? [get('department') as DepartmentCode] : undefined,
    status: get('status') ? [get('status') as IncidentStatus] : undefined,
    severity: get('severity') ? [get('severity') as Severity] : undefined,
    reported_from: get('from') || undefined,
    reported_to: get('to') || undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const priorities = usePriorityLookup();
  const plans = usePlanLookup();

  const pageLocal = Boolean(get('q') || get('type') || get('priority'));
  const rows = useMemo(
    () =>
      (query.data?.items ?? []).filter((row) => {
        const i = row.incident;
        if (!matches(get('q'), i.incident_number, i.title, i.description, i.location_description, i.incident_type)) return false;
        if (get('type') && i.incident_type !== get('type')) return false;
        if (get('priority')) {
          const entry = priorities.lookup.get(i.id);
          if ((entry?.effective_level ?? entry?.priority_level) !== get('priority')) return false;
        }
        return true;
      }),
    [query.data, priorities.lookup, get],
  );

  return (
    <>
      <Toolbar
        get={get}
        update={update}
        searchHint="Department, status, severity and dates filter on the server. Search, incident type and AI priority narrow the page shown, because the server has no text-search or type filter for incidents yet."
      >
        <Select label="Department" value={get('department')} onChange={(v) => update({ department: v })}>
          <option value="">All</option>
          {DEPARTMENTS.map((d) => (
            <option key={d.code} value={d.code}>
              {d.name}
            </option>
          ))}
        </Select>
        <Select label="Status" value={get('status')} onChange={(v) => update({ status: v })}>
          <option value="">All</option>
          {INCIDENT_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABEL[s]}
            </option>
          ))}
        </Select>
        <Select label="Reported severity" value={get('severity')} onChange={(v) => update({ severity: v })}>
          <option value="">All</option>
          {LEVELS.map((s) => (
            <option key={s} value={s}>
              {SEVERITY_LABEL[s]}
            </option>
          ))}
        </Select>
        <Select label="AI priority" value={get('priority')} onChange={(v) => update({ priority: v })}>
          <option value="">All</option>
          {LEVELS.map((s) => (
            <option key={s} value={s}>
              {SEVERITY_LABEL[s]}
            </option>
          ))}
        </Select>
        <Select label="Incident type" value={get('type')} onChange={(v) => update({ type: v })}>
          <option value="">All</option>
          {INCIDENT_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {humanize(c)}
            </option>
          ))}
        </Select>
        <DateInput label="Reported from" value={get('from')} onChange={(v) => update({ from: v })} />
        <DateInput label="Reported to" value={get('to')} onChange={(v) => update({ to: v })} />
      </Toolbar>

      {priorities.isSuccess && !priorities.run ? (
        <Notice title="No AI prioritisation has been run yet">
          The AI priority column fills in once an administrator runs a prioritisation on the{' '}
          <Link className="font-medium underline" to="/ai-priority">
            AI Priority Management
          </Link>{' '}
          page.
        </Notice>
      ) : null}

      <section aria-label="Incident records" className="rounded-lg border border-slate-200 bg-white shadow-xs">
        {query.isPending ? (
          <SkeletonRows rows={8} />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState title={query.data.total === 0 ? 'No incidents match these filters' : 'Nothing on this page matches'}>
            {query.data.total === 0
              ? 'Incident reports submitted from the mobile app appear here.'
              : `${formatNumber(query.data.total)} incidents match the server filters; the search, type or AI priority filter excludes the ${query.data.items.length} on this page.`}
          </EmptyState>
        ) : (
          <>
            {pageLocal ? (
              <p className="border-b border-slate-100 px-4 py-2 text-xs text-slate-500">
                Showing {rows.length} of the {query.data.items.length} incidents on this page that match your search.
              </p>
            ) : null}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1180px] text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                    <th scope="col" className="px-4 py-2 font-medium">Incident</th>
                    <th scope="col" className="px-3 py-2 font-medium">Type</th>
                    <th scope="col" className="px-3 py-2 font-medium">Reported by</th>
                    <th scope="col" className="px-3 py-2 font-medium">Department</th>
                    <th scope="col" className="px-3 py-2 font-medium">Reported</th>
                    <th scope="col" className="px-3 py-2 font-medium">GPS</th>
                    <th scope="col" className="px-3 py-2 font-medium">Status</th>
                    <th scope="col" className="px-3 py-2 font-medium">AI priority</th>
                    <th scope="col" className="px-3 py-2 font-medium">Administrator decision</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((row) => {
                    const i = row.incident;
                    const open = () => navigate(`/records/incidents/${i.id}`);
                    return (
                      <tr key={i.id} onClick={open} className="cursor-pointer align-top hover:bg-slate-50/70">
                        <td className="max-w-[22rem] px-4 py-2.5">
                          <Link to={`/records/incidents/${i.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-slate-900 hover:text-brand-700 hover:underline">
                            {i.title}
                          </Link>
                          <p className="mt-0.5 flex flex-wrap items-center gap-x-2">
                            <Reference value={i.incident_number} />
                            <Badge tone={SEVERITY_TONE[i.severity]}>{SEVERITY_LABEL[i.severity]}</Badge>
                          </p>
                          {i.description ? <p className="mt-1 line-clamp-2 text-xs text-slate-500">{i.description}</p> : null}
                        </td>
                        <td className="px-3 py-2.5 text-xs text-slate-700">{humanize(i.incident_type)}</td>
                        <td className="px-3 py-2.5 text-xs text-slate-600">{actorLabel(i.reported_by, user.id)}</td>
                        <td className="whitespace-nowrap px-3 py-2.5"><DepartmentLabel code={i.department.code} /></td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-600">
                          <time dateTime={i.reported_at}>{formatDateTime(i.reported_at)}</time>
                        </td>
                        <td className="px-3 py-2.5"><Coordinates latitude={i.latitude} longitude={i.longitude} /></td>
                        <td className="px-3 py-2.5"><Badge tone={STATUS_TONE[i.status]} dot>{STATUS_LABEL[i.status]}</Badge></td>
                        <td className="px-3 py-2.5"><AiPriorityCell entry={priorities.lookup.get(i.id)} loaded={!priorities.isPending} truncated={priorities.truncated} /></td>
                        <td className="px-3 py-2.5"><DecisionCell plan={plans.lookup.get(i.id)} item={row} truncated={plans.truncated} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
        {query.data ? <Pagination total={query.data.total} limit={PAGE_SIZE} offset={offset} onChange={(o) => update({ offset: String(o) })} /> : null}
      </section>
      <p className="text-xs text-slate-500">
        Reporting workers are shown by user ID: the server has no endpoint to look up another user’s name.
      </p>
    </>
  );
}

function PlannedRecords({ get, update, offset }: FilterProps) {
  const navigate = useNavigate();
  const { user } = useSession();
  const departments = useDepartments();
  const departmentId = departments.data?.find((d) => d.code === get('department'))?.id;
  const query = usePlannedWorkRecords({
    status: (get('status') as PlannedWorkStatus) || undefined,
    department_id: departmentId,
    limit: PAGE_SIZE,
    offset,
  });
  const plans = usePlanLookup();
  const rows = (query.data?.items ?? []).filter((w) => {
    if (!matches(get('q'), w.work_number, w.title, w.description, w.location_description, w.work_type)) return false;
    if (get('from') && w.planned_end.slice(0, 10) < get('from')) return false;
    if (get('to') && w.planned_start.slice(0, 10) > get('to')) return false;
    return true;
  });
  const waitingForDepartment = Boolean(get('department')) && !departmentId && departments.isPending;

  return (
    <>
      <Toolbar
        get={get}
        update={update}
        searchHint="Department and status filter on the server. Search and the date window narrow the page shown: the server has no text search or date filter for planned work yet."
      >
        <Select label="Department" value={get('department')} onChange={(v) => update({ department: v })}>
          <option value="">All</option>
          {DEPARTMENTS.map((d) => (
            <option key={d.code} value={d.code}>
              {d.name}
            </option>
          ))}
        </Select>
        <Select label="Status" value={get('status')} onChange={(v) => update({ status: v })}>
          <option value="">All</option>
          {WORK_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABEL[s]}
            </option>
          ))}
        </Select>
        <DateInput label="Active from" value={get('from')} onChange={(v) => update({ from: v })} />
        <DateInput label="Active to" value={get('to')} onChange={(v) => update({ to: v })} />
      </Toolbar>

      <section aria-label="Planned-work records" className="rounded-lg border border-slate-200 bg-white shadow-xs">
        {query.isPending || waitingForDepartment ? (
          <SkeletonRows rows={8} />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState title="No planned work matches these filters">Planned-work requests submitted from the mobile app appear here.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1080px] text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                  <th scope="col" className="px-4 py-2 font-medium">Planned work</th>
                  <th scope="col" className="px-3 py-2 font-medium">Work type</th>
                  <th scope="col" className="px-3 py-2 font-medium">Submitted by</th>
                  <th scope="col" className="px-3 py-2 font-medium">Department</th>
                  <th scope="col" className="px-3 py-2 font-medium">Planned window</th>
                  <th scope="col" className="px-3 py-2 font-medium">GPS</th>
                  <th scope="col" className="px-3 py-2 font-medium">Status</th>
                  <th scope="col" className="px-3 py-2 font-medium">Administrator decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((w) => (
                  <tr key={w.id} onClick={() => navigate(`/records/planned-works/${w.id}`)} className="cursor-pointer align-top hover:bg-slate-50/70">
                    <td className="max-w-[22rem] px-4 py-2.5">
                      <Link to={`/records/planned-works/${w.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-slate-900 hover:text-brand-700 hover:underline">
                        {w.title}
                      </Link>
                      <p className="mt-0.5"><Reference value={w.work_number} /></p>
                      {w.description ? <p className="mt-1 line-clamp-2 text-xs text-slate-500">{w.description}</p> : null}
                    </td>
                    <td className="px-3 py-2.5 text-xs text-slate-700">{humanize(w.work_type)}</td>
                    <td className="px-3 py-2.5 text-xs text-slate-600">{actorLabel(w.submitted_by, user.id)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5"><DepartmentLabel code={w.department.code} /></td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-600">
                      {formatDateTime(w.planned_start)} – {formatDateTime(w.planned_end)}
                    </td>
                    <td className="px-3 py-2.5"><Coordinates latitude={w.latitude} longitude={w.longitude} /></td>
                    <td className="px-3 py-2.5"><Badge tone={STATUS_TONE[w.status]} dot>{STATUS_LABEL[w.status]}</Badge></td>
                    <td className="px-3 py-2.5"><DecisionCell plan={plans.lookup.get(w.id)} truncated={plans.truncated} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {query.data ? <Pagination total={query.data.total} limit={PAGE_SIZE} offset={offset} onChange={(o) => update({ offset: String(o) })} /> : null}
      </section>
      <p className="text-xs text-slate-500">AI prioritisation ranks open incidents only; planned work is checked by the central agent’s preflight analysis on each record’s page.</p>
    </>
  );
}
