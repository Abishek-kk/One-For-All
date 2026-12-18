import { Bot, ChevronDown, ChevronRight, ClipboardCheck, FileText, History, ListChecks, Map as MapIcon, ShieldCheck, User as UserIcon } from 'lucide-react';
import { Fragment, useState } from 'react';
import { Link } from 'react-router-dom';

import type { AuditEntityType, AuditEntry, AuditQuery } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { Notice, PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useAuditFacets, useAuditLogs } from '@/data/live';
import { inputClass } from '@/lib/forms';
import { formatDateTime, formatNumber, humanize } from '@/lib/format';

const PAGE_SIZE = 50;

const ENTITY_ICON: Partial<Record<AuditEntityType, typeof FileText>> = {
  INCIDENT: FileText,
  PLANNED_WORK: MapIcon,
  ACTION_PLAN: ClipboardCheck,
  APPROVAL: ShieldCheck,
  TASK: ListChecks,
  TASK_PROGRESS_UPDATE: ListChecks,
  USER: UserIcon,
};

/** Where a log entry's record opens in the console, when it has a page. */
function recordLink(entry: AuditEntry): string | null {
  if (!entry.entity_id) return null;
  switch (entry.entity_type) {
    case 'INCIDENT':
      return `/records/incidents/${entry.entity_id}`;
    case 'PLANNED_WORK':
      return `/records/planned-works/${entry.entity_id}`;
    case 'ACTION_PLAN':
      return `/ai-recommendations/${entry.entity_id}`;
    case 'TASK':
      return '/tasks';
    default:
      return null;
  }
}

/** Start of the given local day, or of the day after it, as an ISO timestamp. */
function dayBoundary(day: string, nextDay = false): string | undefined {
  if (!day) return undefined;
  const date = new Date(`${day}T00:00:00`);
  if (nextDay) date.setDate(date.getDate() + 1);
  return date.toISOString();
}

function Values({ title, values }: { title: string; values: Record<string, unknown> | null }) {
  return (
    <div className="min-w-0 flex-1">
      <p className="text-xs font-medium text-slate-500">{title}</p>
      {values && Object.keys(values).length > 0 ? (
        <pre className="mt-1 max-h-64 overflow-auto rounded-md bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-700 ring-1 ring-inset ring-slate-200">
          {JSON.stringify(values, null, 2)}
        </pre>
      ) : (
        <p className="mt-1 text-xs text-slate-400">—</p>
      )}
    </div>
  );
}

function Actor({ entry }: { entry: AuditEntry }) {
  if (!entry.actor)
    return (
      <span className="flex items-center gap-1.5 text-slate-700">
        <Bot className="size-3.5 text-slate-400" aria-hidden />
        Urban ATC (automated)
      </span>
    );
  return (
    <span className="block">
      <span className="font-medium text-slate-800">{entry.actor.full_name}</span>
      <span className="block text-[11px] text-slate-500">
        {entry.actor.employee_id} · {entry.actor.role}
        {entry.actor.department ? ` · ${entry.actor.department}` : ''}
      </span>
    </span>
  );
}

export function AuditLogsPage() {
  const [search, setSearch] = useState('');
  const [action, setAction] = useState('');
  const [entityType, setEntityType] = useState<AuditEntityType | ''>('');
  const [who, setWho] = useState<'' | 'system'>('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<number | null>(null);

  const query: AuditQuery = {
    q: search.trim() || undefined,
    action: action ? [action] : undefined,
    entity_type: entityType || undefined,
    system: who === 'system' || undefined,
    since: dayBoundary(from),
    until: dayBoundary(to, true),
    limit: PAGE_SIZE,
    offset,
  };
  const logs = useAuditLogs(query);
  const facets = useAuditFacets();

  /** Every filter change starts again from the first page. */
  const filter =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      set(value);
      setOffset(0);
      setOpen(null);
    };
  const filtered = Boolean(search || action || entityType || who || from || to);

  return (
    <div className="mx-auto max-w-[1200px] space-y-4">
      <PageHeader title="Audit logs" description="Who did what, and when. Read-only: entries cannot be changed or deleted." />

      <Panel
        title="Activity"
        description={logs.data ? `${formatNumber(logs.data.total)} ${logs.data.total === 1 ? 'entry' : 'entries'} in your scope${filtered ? ' matching the filters' : ''}` : 'Every recorded change in your scope, newest first.'}
      >
        <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-6">
          <div className="lg:col-span-2">
            <label htmlFor="audit-search" className="block text-xs font-medium text-slate-600">
              Search
            </label>
            <input id="audit-search" type="search" className={`${inputClass} mt-1`} placeholder="Words in the action or description" value={search} onChange={(e) => filter(setSearch)(e.target.value)} />
          </div>
          <div>
            <label htmlFor="audit-action" className="block text-xs font-medium text-slate-600">
              Action
            </label>
            <select id="audit-action" className={`${inputClass} mt-1`} value={action} onChange={(e) => filter(setAction)(e.target.value)}>
              <option value="">All actions</option>
              {facets.data?.actions.map((a) => (
                <option key={a} value={a}>
                  {humanize(a)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="audit-entity" className="block text-xs font-medium text-slate-600">
              Record type
            </label>
            <select id="audit-entity" className={`${inputClass} mt-1`} value={entityType} onChange={(e) => filter(setEntityType)(e.target.value as AuditEntityType | '')}>
              <option value="">All records</option>
              {facets.data?.entity_types.map((t) => (
                <option key={t} value={t}>
                  {humanize(t)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="audit-from" className="block text-xs font-medium text-slate-600">
              From
            </label>
            <input id="audit-from" type="date" className={`${inputClass} mt-1`} value={from} max={to || undefined} onChange={(e) => filter(setFrom)(e.target.value)} />
          </div>
          <div>
            <label htmlFor="audit-to" className="block text-xs font-medium text-slate-600">
              To
            </label>
            <input id="audit-to" type="date" className={`${inputClass} mt-1`} value={to} min={from || undefined} onChange={(e) => filter(setTo)(e.target.value)} />
          </div>
          <div className="flex flex-wrap items-center gap-4 sm:col-span-2 lg:col-span-6">
            <fieldset className="flex items-center gap-3 text-xs text-slate-700">
              <legend className="sr-only">Made by</legend>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="audit-who" checked={who === ''} onChange={() => filter(setWho)('')} />
                Everyone
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="audit-who" checked={who === 'system'} onChange={() => filter(setWho)('system')} />
                Urban ATC (automated) only
              </label>
            </fieldset>
            {filtered ? (
              <button
                type="button"
                className="text-xs font-medium text-brand-700 hover:underline"
                onClick={() => {
                  setSearch('');
                  setAction('');
                  setEntityType('');
                  setWho('');
                  setFrom('');
                  setTo('');
                  setOffset(0);
                  setOpen(null);
                }}
              >
                Clear filters
              </button>
            ) : null}
          </div>
        </div>

        {logs.isPending ? (
          <SkeletonRows rows={8} />
        ) : logs.isError ? (
          <ErrorState error={logs.error} onRetry={() => logs.refetch()} />
        ) : logs.data.items.length === 0 ? (
          <EmptyState title={filtered ? 'No entries match these filters' : 'No activity recorded yet'} icon={<History className="size-5" />} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                    <th scope="col" className="w-8 px-2 py-2">
                      <span className="sr-only">Details</span>
                    </th>
                    <th scope="col" className="px-2 py-2 font-medium">Time</th>
                    <th scope="col" className="px-3 py-2 font-medium">Who</th>
                    <th scope="col" className="px-3 py-2 font-medium">Action</th>
                    <th scope="col" className="px-3 py-2 font-medium">Record</th>
                    <th scope="col" className="px-3 py-2 font-medium">Description</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.data.items.map((entry) => {
                    const Icon = ENTITY_ICON[entry.entity_type] ?? History;
                    const link = recordLink(entry);
                    const expanded = open === entry.id;
                    const hasValues = Boolean(entry.old_values || entry.new_values);
                    return (
                      <Fragment key={entry.id}>
                        <tr className="align-top">
                          <td className="px-2 py-2.5">
                            {hasValues ? (
                              <button
                                type="button"
                                className="rounded p-0.5 text-slate-500 hover:bg-slate-100"
                                aria-expanded={expanded}
                                aria-label={expanded ? 'Hide before and after values' : 'Show before and after values'}
                                onClick={() => setOpen(expanded ? null : entry.id)}
                              >
                                {expanded ? <ChevronDown className="size-4" aria-hidden /> : <ChevronRight className="size-4" aria-hidden />}
                              </button>
                            ) : null}
                          </td>
                          <td className="whitespace-nowrap px-2 py-2.5 text-xs text-slate-600">
                            <time dateTime={entry.created_at}>{formatDateTime(entry.created_at)}</time>
                          </td>
                          <td className="px-3 py-2.5 text-xs">
                            <Actor entry={entry} />
                          </td>
                          <td className="px-3 py-2.5">
                            <span className="flex items-center gap-2">
                              <Icon className="size-4 shrink-0 text-slate-400" aria-hidden />
                              <span className="font-medium text-slate-900">{humanize(entry.action)}</span>
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-xs">
                            <Badge tone="muted">{humanize(entry.entity_type)}</Badge>
                            {entry.entity_label ? (
                              <span className="mt-1 block max-w-[16rem] text-slate-700">
                                {link ? (
                                  <Link to={link} className="font-medium text-brand-700 hover:underline">
                                    {entry.entity_label}
                                  </Link>
                                ) : (
                                  entry.entity_label
                                )}
                              </span>
                            ) : null}
                          </td>
                          <td className="px-3 py-2.5 text-xs text-slate-600">{entry.description ?? '—'}</td>
                        </tr>
                        {expanded ? (
                          <tr className="bg-slate-50/50">
                            <td />
                            <td colSpan={5} className="px-2 pb-3 pt-1">
                              <div className="flex flex-col gap-3 md:flex-row">
                                <Values title="Before" values={entry.old_values} />
                                <Values title="After" values={entry.new_values} />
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
            <Pagination
              total={logs.data.total}
              limit={PAGE_SIZE}
              offset={offset}
              onChange={(next) => {
                setOffset(next);
                setOpen(null);
              }}
            />
          </>
        )}
      </Panel>
      <Notice>
        The server adds an entry for every change it makes, such as submissions, AI analyses, escalations, plan decisions, task
        assignments and progress updates. Entries can’t be edited or deleted. Department administrators see their department’s activity;
        the central administrator sees the whole city. New entries appear within 30 seconds.
      </Notice>
    </div>
  );
}
