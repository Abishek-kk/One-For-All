import { ClipboardList, Lock, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import type { PlanSummary } from '@/api/aiTypes';
import { Reference } from '@/components/dashboard/RecordCells';
import { PriorityBadge } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MissingEndpoint, PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { usePlan, usePlans } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';
import { ACTION_PRIORITY_TONE, actionDepartmentName, PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';

const PAGE_SIZE = 10;
/** Only a human approval makes a plan's actions executable. Plans in any other status are not
 * requested here at all, so an unapproved recommendation can never be offered for assignment. */
const APPROVED = ['APPROVED', 'UNDER_EXECUTION'] as const;
const TASK_STATUSES = ['Assigned', 'Accepted', 'In progress', 'Blocked', 'Completed', 'Cancelled'];

const TASK_ENDPOINTS = [
  'GET /tasks (approved tasks in scope, with status, assignee, location, priority and schedule)',
  'POST /tasks (create and assign a task from an approved plan action)',
  'PATCH /tasks/{id}/assignee (reassign, where authorised)',
  'GET /tasks/{id}/updates (worker progress updates and photographs)',
  'GET /users?role=FIELD_WORKER&department=… (field workers an administrator may assign)',
];

function ApprovedPlan({ summary }: { summary: PlanSummary }) {
  const plan = usePlan(summary.plan_id);
  const subjectLink = summary.subject.type === 'INCIDENT' ? `/records/incidents/${summary.subject.id}` : `/records/planned-works/${summary.subject.id}`;
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <Link to={`/ai-recommendations/${summary.plan_id}`} className="font-medium text-slate-900 hover:underline">
          {summary.title}
        </Link>
        <Reference value={summary.plan_number} />
        <Badge tone={PLAN_STATUS_TONE[summary.status]}>{PLAN_STATUS_LABEL[summary.status]}</Badge>
        {summary.priority_level ? <PriorityBadge level={summary.priority_level} /> : null}
      </div>
      <p className="mt-0.5 text-xs text-slate-500">
        Location: <Link to={subjectLink} className="text-brand-700 hover:underline">{summary.subject.reference} · {summary.subject.title}</Link>
        {plan.data?.approved_at ? ` · approved ${formatDateTime(plan.data.approved_at)}` : ''}
      </p>
      {plan.isPending ? (
        <SkeletonRows rows={2} />
      ) : plan.isError ? (
        <ErrorState error={plan.error} compact />
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[760px] text-xs">
            <thead>
              <tr className="text-left text-slate-500">
                <th scope="col" className="py-1.5 pr-3 font-medium">Step</th>
                <th scope="col" className="py-1.5 pr-3 font-medium">Action</th>
                <th scope="col" className="py-1.5 pr-3 font-medium">Department</th>
                <th scope="col" className="py-1.5 pr-3 font-medium">Priority</th>
                <th scope="col" className="py-1.5 pr-3 font-medium">Schedule</th>
                <th scope="col" className="py-1.5 font-medium">Assignment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {plan.data.plan.actions
                .filter((a) => a.executable)
                .sort((a, b) => a.sequence - b.sequence)
                .map((a) => (
                  <tr key={a.action_id} className="align-top">
                    <td className="py-2 pr-3 tabular-nums text-slate-600">{a.sequence}</td>
                    <td className="py-2 pr-3 text-slate-800">{a.description}</td>
                    <td className="whitespace-nowrap py-2 pr-3 text-slate-700">{actionDepartmentName(a.department)}</td>
                    <td className="py-2 pr-3"><Badge tone={ACTION_PRIORITY_TONE[a.priority]}>{humanize(a.priority)}</Badge></td>
                    <td className="py-2 pr-3 text-slate-600">
                      {humanize(a.schedule.timing)}
                      {a.schedule.target_by ? ` · by ${formatDateTime(a.schedule.target_by)}` : ''}
                    </td>
                    <td className="py-2">
                      <Button className="!py-1 text-xs" disabled title="The server has no task assignment endpoint yet">
                        <UserPlus className="size-3.5" aria-hidden /> Assign
                      </Button>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
          {plan.data.plan.actions.some((a) => !a.executable) ? <p className="mt-1 text-[11px] text-slate-500">Actions the plan marks as not executable (coordination, information) are not listed.</p> : null}
        </div>
      )}
    </li>
  );
}

export function TasksPage() {
  const [offset, setOffset] = useState(0);
  const plans = usePlans({ status: [...APPROVED], limit: PAGE_SIZE, offset });

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader title="Task management" description="Field tasks created from approved action plans, their assignment and progress." />

      <MissingEndpoint feature="Task assignment and monitoring" endpoints={TASK_ENDPOINTS}>
        The server has a tasks table (statuses {TASK_STATUSES.join(', ')}) but no endpoint to create, assign, reassign or read tasks or their
        progress updates. The mobile app also keeps tasks on the device until the server offers them. Nothing on this page can assign work
        until these endpoints exist.
      </MissingEndpoint>

      <Panel
        title="Approved plans ready for task assignment"
        description="Only plans an administrator has approved are listed. A recommendation awaiting approval cannot become an executable task."
      >
        {plans.isPending ? (
          <SkeletonRows rows={4} />
        ) : plans.isError ? (
          <ErrorState error={plans.error} onRetry={() => plans.refetch()} />
        ) : plans.data.items.length === 0 ? (
          <EmptyState title="No approved plans" icon={<Lock className="size-5" />}>
            Plans appear here once approved. Plans awaiting a decision are on the AI recommendations page.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {plans.data.items.map((p) => (
              <ApprovedPlan key={p.plan_id} summary={p} />
            ))}
          </ul>
        )}
        {plans.data ? <Pagination total={plans.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      </Panel>

      <Panel title="Task monitoring" description="Assigned tasks, worker progress updates and uploaded photographs.">
        <EmptyState title="Not connected" icon={<ClipboardList className="size-5" />}>
          Task status, progress updates and photographs appear here once the server offers a task endpoint.
        </EmptyState>
      </Panel>

    </div>
  );
}
