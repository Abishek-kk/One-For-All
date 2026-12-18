import { ClipboardList, Lock, UserPlus, Users } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import type { PlanAction, PlanSummary } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import type { DepartmentCode, FieldTask, TaskStatus } from '@/api/types';
import { Reference } from '@/components/dashboard/RecordCells';
import { PriorityBadge } from '@/components/records/Cells';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Dialog, Field } from '@/components/ui/Dialog';
import { PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useFieldWorkers, usePlan, usePlans, useServerAction, useTasks, useTaskUpdates } from '@/data/live';
import { departmentName } from '@/lib/departments';
import { formatDateTime, humanize } from '@/lib/format';
import { inputClass } from '@/lib/forms';
import { ACTION_PRIORITY_TONE, actionDepartmentName, PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';
import type { Tone } from '@/lib/status';

const PAGE_SIZE = 10;
/** Only a human approval makes a plan's actions executable. Plans in any other status are not
 * requested here at all, so an unapproved recommendation can never be offered for assignment. */
const APPROVED = ['APPROVED', 'UNDER_EXECUTION'] as const;

const TASK_STATUS_LABEL: Record<TaskStatus, string> = {
  ASSIGNED: 'Assigned',
  ACCEPTED: 'Accepted',
  IN_PROGRESS: 'In progress',
  BLOCKED: 'Blocked',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
};
const TASK_STATUS_TONE: Record<TaskStatus, Tone> = {
  ASSIGNED: 'info',
  ACCEPTED: 'info',
  IN_PROGRESS: 'progress',
  BLOCKED: 'danger',
  COMPLETED: 'success',
  CANCELLED: 'muted',
};
const FILTERS: [string, TaskStatus[] | undefined][] = [
  ['Open', ['ASSIGNED', 'ACCEPTED', 'IN_PROGRESS', 'BLOCKED']],
  ['Blocked', ['BLOCKED']],
  ['Completed', ['COMPLETED']],
  ['All', undefined],
];

function TaskStatusBadge({ status }: { status: TaskStatus }) {
  return (
    <Badge tone={TASK_STATUS_TONE[status]} dot>
      {TASK_STATUS_LABEL[status]}
    </Badge>
  );
}

function WorkerSelect({ department, value, onChange, exclude }: { department: DepartmentCode; value: string; onChange: (id: string) => void; exclude?: string }) {
  const workers = useFieldWorkers(department);
  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)} disabled={workers.isPending}>
      <option value="">{workers.isPending ? 'Loading field workers…' : 'Choose a field worker…'}</option>
      {(workers.data ?? [])
        .filter((w) => w.id !== exclude)
        .map((w) => (
          <option key={w.id} value={w.id}>
            {w.full_name} ({w.employee_id}) · {w.open_tasks} open task{w.open_tasks === 1 ? '' : 's'}
          </option>
        ))}
    </select>
  );
}

function AssignDialog({ plan, action, onClose }: { plan: PlanSummary; action: PlanAction; onClose: () => void }) {
  const [worker, setWorker] = useState('');
  const submit = useServerAction(() => serverApi.createTask({ action_plan_id: plan.plan_id, action_id: action.action_id, assigned_to: worker }));
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Assign ${plan.plan_number} ${action.action_id}`}
      description={action.description}
      submitLabel="Assign task"
      submitDisabled={!worker}
      pending={submit.isPending}
      error={submit.error}
      onSubmit={() => submit.mutate(undefined, { onSuccess: onClose })}
    >
      <Field label={`Field worker (${actionDepartmentName(action.department)})`} htmlFor="assign-worker" hint="The worker sees the task in the mobile app.">
        <WorkerSelect department={action.department as DepartmentCode} value={worker} onChange={setWorker} />
      </Field>
    </Dialog>
  );
}

function ApprovedPlan({ summary, tasks }: { summary: PlanSummary; tasks: FieldTask[] }) {
  const plan = usePlan(summary.plan_id);
  const [assigning, setAssigning] = useState<PlanAction | null>(null);
  const subjectLink = summary.subject.type === 'INCIDENT' ? `/records/incidents/${summary.subject.id}` : `/records/planned-works/${summary.subject.id}`;
  const taskFor = (actionId: string) => tasks.find((t) => t.action_plan_id === summary.plan_id && t.plan_action_id === actionId && t.status !== 'CANCELLED');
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
        Location:{' '}
        <Link to={subjectLink} className="text-brand-700 hover:underline">
          {summary.subject.reference} · {summary.subject.title}
        </Link>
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
                .map((a) => {
                  const task = taskFor(a.action_id);
                  return (
                    <tr key={a.action_id} className="align-top">
                      <td className="py-2 pr-3 tabular-nums text-slate-600">{a.sequence}</td>
                      <td className="py-2 pr-3 text-slate-800">{a.description}</td>
                      <td className="whitespace-nowrap py-2 pr-3 text-slate-700">{actionDepartmentName(a.department)}</td>
                      <td className="py-2 pr-3">
                        <Badge tone={ACTION_PRIORITY_TONE[a.priority]}>{humanize(a.priority)}</Badge>
                      </td>
                      <td className="py-2 pr-3 text-slate-600">
                        {humanize(a.schedule.timing)}
                        {a.schedule.target_by ? ` · by ${formatDateTime(a.schedule.target_by)}` : ''}
                      </td>
                      <td className="py-2">
                        {task ? (
                          <span className="flex flex-col gap-1">
                            <TaskStatusBadge status={task.status} />
                            <span className="text-slate-600">
                              {task.assignee.full_name} · {task.progress}%
                            </span>
                          </span>
                        ) : (
                          <Button className="!py-1 text-xs" onClick={() => setAssigning(a)}>
                            <UserPlus className="size-3.5" aria-hidden /> Assign
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
          {plan.data.plan.actions.some((a) => !a.executable) ? (
            <p className="mt-1 text-[11px] text-slate-500">Actions the plan marks as not executable (central coordination) are not listed.</p>
          ) : null}
        </div>
      )}
      {assigning ? <AssignDialog plan={summary} action={assigning} onClose={() => setAssigning(null)} /> : null}
    </li>
  );
}

function ReassignDialog({ task, onClose }: { task: FieldTask; onClose: () => void }) {
  const [worker, setWorker] = useState('');
  const [reason, setReason] = useState('');
  const submit = useServerAction(() => serverApi.reassignTask(task.id, worker, reason.trim()));
  return (
    <Dialog
      open
      onClose={onClose}
      title="Reassign task"
      description={`${task.title} · currently ${task.assignee.full_name}`}
      submitLabel="Reassign"
      submitDisabled={!worker || reason.trim().length < 3}
      pending={submit.isPending}
      error={submit.error}
      onSubmit={() => submit.mutate(undefined, { onSuccess: onClose })}
    >
      <Field label={`New field worker (${departmentName(task.department)})`} htmlFor="reassign-worker">
        <WorkerSelect department={task.department} value={worker} onChange={setWorker} exclude={task.assignee.id} />
      </Field>
      <Field label="Reason" htmlFor="reassign-reason" hint="Required. Shown in the task's timeline.">
        <textarea id="reassign-reason" rows={2} className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Dialog>
  );
}

function TaskTimeline({ task }: { task: FieldTask }) {
  const updates = useTaskUpdates(task.id);
  if (updates.isPending) return <SkeletonRows rows={2} />;
  if (updates.isError) return <ErrorState error={updates.error} compact />;
  if (updates.data.length === 0) return <p className="text-xs text-slate-500">No updates from the field yet.</p>;
  return (
    <ol className="space-y-1.5 border-l border-slate-200 pl-3">
      {updates.data.map((u) => (
        <li key={u.id} className="text-xs">
          <span className="text-slate-500">{formatDateTime(u.created_at)}</span> · <span className="font-medium text-slate-700">{u.author.full_name}</span>{' '}
          <Badge tone={u.update_type === 'OBSTACLE' || u.update_type === 'ASSISTANCE_REQUEST' ? 'danger' : 'neutral'}>{humanize(u.update_type)}</Badge>
          {u.progress != null ? <span className="ml-1 tabular-nums text-slate-600">{u.progress}%</span> : null}
          <p className="mt-0.5 text-slate-800">{u.note}</p>
        </li>
      ))}
    </ol>
  );
}

function TaskMonitoring() {
  const [filter, setFilter] = useState(0);
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [reassigning, setReassigning] = useState<FieldTask | null>(null);
  const tasks = useTasks({ status: FILTERS[filter][1], limit: PAGE_SIZE, offset });
  return (
    <Panel
      title="Task monitoring"
      description="Assigned tasks and the field workers' progress updates from the mobile app. Refreshes every 30 seconds."
      actions={
        <div role="tablist" aria-label="Task status" className="inline-flex rounded-md bg-slate-100 p-1">
          {FILTERS.map(([label], index) => (
            <button
              key={label}
              role="tab"
              aria-selected={filter === index}
              onClick={() => {
                setFilter(index);
                setOffset(0);
              }}
              className={`rounded px-2.5 py-1 text-xs font-medium ${filter === index ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}
            >
              {label}
            </button>
          ))}
        </div>
      }
    >
      {tasks.isPending ? (
        <SkeletonRows rows={4} />
      ) : tasks.isError ? (
        <ErrorState error={tasks.error} onRetry={() => tasks.refetch()} />
      ) : tasks.data.items.length === 0 ? (
        <EmptyState title="No tasks" icon={<ClipboardList className="size-5" />}>
          Assign an approved plan's actions above; the tasks then appear here with the workers' progress.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-slate-100">
          {tasks.data.items.map((t) => (
            <li key={t.id} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className="text-left text-sm font-medium text-slate-900 hover:underline" onClick={() => setOpen(open === t.id ? null : t.id)} aria-expanded={open === t.id}>
                  {t.title}
                </button>
                <TaskStatusBadge status={t.status} />
                <Badge tone={t.priority === 'URGENT' ? 'danger' : t.priority === 'HIGH' ? 'warning' : 'neutral'}>{humanize(t.priority)}</Badge>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                <span className="flex items-center gap-1">
                  <Users className="size-3.5" aria-hidden /> {t.assignee.full_name} ({t.assignee.employee_id})
                </span>
                <span>{departmentName(t.department)}</span>
                {t.location_description ? <span>{t.location_description}</span> : null}
                {t.due_at ? <span>Due {formatDateTime(t.due_at)}</span> : null}
                <span>Updated {formatDateTime(t.updated_at)}</span>
              </div>
              <div className="mt-2 flex items-center gap-2">
                <div className="h-1.5 w-48 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={t.progress} aria-valuemin={0} aria-valuemax={100} aria-label="Progress">
                  <div className={`h-full ${t.status === 'BLOCKED' ? 'bg-red-500' : 'bg-brand-600'}`} style={{ width: `${t.progress}%` }} />
                </div>
                <span className="text-xs tabular-nums text-slate-600">{t.progress}%</span>
                {t.last_update ? <span className="truncate text-xs text-slate-500">“{t.last_update}”</span> : null}
                {t.status !== 'COMPLETED' && t.status !== 'CANCELLED' ? (
                  <Button className="ml-auto !py-1 text-xs" onClick={() => setReassigning(t)}>
                    Reassign
                  </Button>
                ) : null}
              </div>
              {open === t.id ? (
                <div className="mt-3 rounded-md bg-slate-50 p-3">
                  <p className="mb-2 whitespace-pre-line text-xs text-slate-700">{t.description}</p>
                  <TaskTimeline task={t} />
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {tasks.data ? <Pagination total={tasks.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      {reassigning ? <ReassignDialog task={reassigning} onClose={() => setReassigning(null)} /> : null}
    </Panel>
  );
}

export function TasksPage() {
  const [offset, setOffset] = useState(0);
  const plans = usePlans({ status: [...APPROVED], limit: PAGE_SIZE, offset });
  // Every live task of the listed plans, to show which actions are already assigned.
  const planTasks = useTasks({ limit: 200 });

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <PageHeader title="Task management" description="Field tasks created from approved action plans, their assignment and progress." />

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
              <ApprovedPlan key={p.plan_id} summary={p} tasks={planTasks.data?.items ?? []} />
            ))}
          </ul>
        )}
        {plans.data ? <Pagination total={plans.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} /> : null}
      </Panel>

      <TaskMonitoring />
    </div>
  );
}
