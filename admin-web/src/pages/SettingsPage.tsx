import { Building2, KeyRound, LogOut, Pencil, Plus, ShieldCheck, UserCog, Users } from 'lucide-react';
import { useState } from 'react';

import { credentialStore } from '@/api/credentials';
import { serverApi } from '@/api/endpoints';
import type { DepartmentCode, ManagedDepartment, ManagedUser, RoleCode, UserCreateBody, UserUpdateBody } from '@/api/types';
import { hasPermission, useAuth, useSession } from '@/auth/useAuth';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Dialog, Field } from '@/components/ui/Dialog';
import { Facts, PageHeader, Pagination } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useManagedDepartments, useManagedUsers, useMyProfile, useServerAction } from '@/data/live';
import { DEPARTMENTS, departmentName } from '@/lib/departments';
import { inputClass } from '@/lib/forms';
import { formatDateTime, humanize } from '@/lib/format';

const PAGE_SIZE = 25;
const ROLE_LABEL: Record<RoleCode, string> = {
  FIELD_WORKER: 'Field worker',
  DEPARTMENT_ADMIN: 'Department administrator',
  CENTRAL_ADMIN: 'Central administrator',
};

/** The same rule the server applies, so mistakes show before sending. */
function passwordProblem(password: string): string | null {
  if (password.length < 8) return 'Use at least 8 characters.';
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return 'Use at least one letter and one number.';
  if (password.length > 128) return 'Use at most 128 characters.';
  return null;
}

// --------------------------------------------------------------------------- your account

function ProfilePanel() {
  const { user } = useSession();
  const profile = useMyProfile();
  return (
    <Panel title="Your profile" description="Your name, role and department are managed by the central administrator.">
      <div className="p-4">
        <Facts
          columns={3}
          items={[
            ['Name', user.fullName],
            ['Employee ID', user.employeeId],
            ['Email', user.email],
            ['Phone', profile.data?.phone_number ?? '—'],
            ['Role', user.roleName],
            ['Department', user.department?.name ?? 'All departments (city-wide)'],
            ['Scope', humanize(user.scope)],
            ['Account', profile.data ? humanize(profile.data.account_status) : '—'],
          ]}
        />
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-medium text-slate-700">Your permissions ({user.permissions.length})</summary>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {user.permissions.map((p) => (
              <li key={p}>
                <Badge tone="muted">{p}</Badge>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </Panel>
  );
}

function PasswordPanel() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [done, setDone] = useState(false);
  const change = useServerAction(() => serverApi.changeMyPassword(current, next));
  const problem = next ? passwordProblem(next) : null;
  const mismatch = confirm && confirm !== next ? 'The two new passwords are different.' : null;
  const ready = current && next && confirm && !problem && !mismatch;

  return (
    <Panel title="Change your password" description="You need your current password. Other people's sessions are not affected.">
      <form
        className="grid gap-3 p-4 sm:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready) return;
          setDone(false);
          change.mutate(undefined, {
            onSuccess: () => {
              setCurrent('');
              setNext('');
              setConfirm('');
              setDone(true);
            },
          });
        }}
      >
        <Field label="Current password" htmlFor="pw-current">
          <input id="pw-current" type="password" autoComplete="current-password" className={inputClass} value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password" htmlFor="pw-new" hint={problem ?? 'At least 8 characters, with a letter and a number.'}>
          <input id="pw-new" type="password" autoComplete="new-password" className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} aria-invalid={Boolean(problem)} />
        </Field>
        <Field label="Repeat new password" htmlFor="pw-confirm" hint={mismatch ?? undefined}>
          <input id="pw-confirm" type="password" autoComplete="new-password" className={inputClass} value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-invalid={Boolean(mismatch)} />
        </Field>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
          <Button type="submit" variant="primary" disabled={!ready || change.isPending}>
            <KeyRound className="size-4" aria-hidden />
            {change.isPending ? 'Changing…' : 'Change password'}
          </Button>
          {done ? <p className="text-sm text-emerald-700">Password changed. Use the new one next time you sign in.</p> : null}
          {change.isError ? (
            <p role="alert" className="text-sm text-red-700">
              {(change.error as Error).message}
            </p>
          ) : null}
        </div>
      </form>
    </Panel>
  );
}

function SessionPanel() {
  const { signOut } = useAuth();
  const { mode } = useSession();
  const credentials = credentialStore.get();
  return (
    <Panel title="Session" description="Your sign-in on this browser tab.">
      <div className="space-y-4 p-4">
        <Facts
          columns={3}
          items={[
            ['Data', mode === 'live' ? 'Live data from the Urban ATC server' : 'Demo preview (sample data)'],
            ['Access token renews', credentials ? formatDateTime(new Date(credentials.expiresAt).toISOString()) : '—'],
            ['Session ends', 'When you sign out or close this browser tab'],
          ]}
        />
        <p className="text-xs text-slate-500">
          The access token renews automatically while you work. A deactivated account, or a role change, takes effect on the next request.
        </p>
        <Button onClick={() => signOut()}>
          <LogOut className="size-4" aria-hidden />
          Sign out
        </Button>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------------- user management

function UserDialog({ existing, onClose }: { existing: ManagedUser | null; onClose: () => void }) {
  const [employeeId, setEmployeeId] = useState(existing?.employee_id ?? '');
  const [fullName, setFullName] = useState(existing?.full_name ?? '');
  const [email, setEmail] = useState(existing?.email ?? '');
  const [phone, setPhone] = useState(existing?.phone_number ?? '');
  const [role, setRole] = useState<RoleCode>(existing?.role.code ?? 'FIELD_WORKER');
  const [department, setDepartment] = useState<DepartmentCode | ''>(existing?.department?.code ?? '');
  const [password, setPassword] = useState('');
  const central = role === 'CENTRAL_ADMIN';
  const problem = !existing && password ? passwordProblem(password) : null;

  const save = useServerAction(() => {
    const dept = central ? null : (department as DepartmentCode);
    if (!existing) {
      const body: UserCreateBody = { employee_id: employeeId, full_name: fullName, email, phone_number: phone || null, role, department: dept, password };
      return serverApi.createUser(body);
    }
    const body: UserUpdateBody = {};
    if (fullName !== existing.full_name) body.full_name = fullName;
    if (email !== existing.email) body.email = email;
    if ((phone || null) !== existing.phone_number) body.phone_number = phone || null;
    if (role !== existing.role.code) body.role = role;
    if (dept !== (existing.department?.code ?? null)) body.department = dept;
    return serverApi.updateUser(existing.id, body);
  });

  const ready = fullName.trim().length >= 2 && email.includes('@') && (central || department) && (existing || (employeeId.trim() && password && !problem));

  return (
    <Dialog
      open
      onClose={onClose}
      title={existing ? `Edit ${existing.full_name}` : 'Add a user'}
      description={existing ? `Employee ID ${existing.employee_id} cannot be changed.` : 'Field workers sign in to the mobile app; administrators to this website.'}
      submitLabel={existing ? 'Save changes' : 'Create user'}
      submitDisabled={!ready}
      pending={save.isPending}
      error={save.error}
      onSubmit={() => save.mutate(undefined, { onSuccess: onClose })}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        {existing ? null : (
          <Field label="Employee ID" htmlFor="u-emp" hint="For example WM-1003. Used to sign in.">
            <input id="u-emp" className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value.toUpperCase())} maxLength={20} />
          </Field>
        )}
        <Field label="Full name" htmlFor="u-name">
          <input id="u-name" className={inputClass} value={fullName} onChange={(e) => setFullName(e.target.value)} maxLength={150} />
        </Field>
        <Field label="Email" htmlFor="u-email">
          <input id="u-email" type="email" className={inputClass} value={email} onChange={(e) => setEmail(e.target.value)} maxLength={254} />
        </Field>
        <Field label="Phone (optional)" htmlFor="u-phone">
          <input id="u-phone" type="tel" className={inputClass} value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={20} />
        </Field>
        <Field label="Role" htmlFor="u-role">
          <select id="u-role" className={inputClass} value={role} onChange={(e) => setRole(e.target.value as RoleCode)}>
            {Object.entries(ROLE_LABEL).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Department" htmlFor="u-dept" hint={central ? 'Central administrators work across all departments.' : undefined}>
          <select id="u-dept" className={inputClass} value={central ? '' : department} disabled={central} onChange={(e) => setDepartment(e.target.value as DepartmentCode)}>
            <option value="">{central ? 'All departments' : 'Choose…'}</option>
            {DEPARTMENTS.map((d) => (
              <option key={d.code} value={d.code}>
                {d.name}
              </option>
            ))}
          </select>
        </Field>
        {existing ? null : (
          <Field label="Initial password" htmlFor="u-pw" hint={problem ?? 'Give it to the person; they can change it in Settings.'}>
            <input id="u-pw" type="text" autoComplete="off" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} aria-invalid={Boolean(problem)} />
          </Field>
        )}
      </div>
      {existing && (role !== existing.role.code || (central ? null : department) !== (existing.department?.code ?? null)) ? (
        <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Changing the role or department changes what this person can see and do straight away. People with open tasks must have them reassigned first.
        </p>
      ) : null}
    </Dialog>
  );
}

function ResetPasswordDialog({ person, onClose }: { person: ManagedUser; onClose: () => void }) {
  const [password, setPassword] = useState('');
  const problem = password ? passwordProblem(password) : null;
  const reset = useServerAction(() => serverApi.resetUserPassword(person.id, password));
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Set a new password for ${person.full_name}`}
      description="Use this when someone has forgotten their password. Give them the new one in person."
      submitLabel="Set password"
      submitDisabled={!password || Boolean(problem)}
      pending={reset.isPending}
      error={reset.error}
      onSubmit={() => reset.mutate(undefined, { onSuccess: onClose })}
    >
      <Field label="New password" htmlFor="reset-pw" hint={problem ?? 'At least 8 characters, with a letter and a number.'}>
        <input id="reset-pw" type="text" autoComplete="off" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
    </Dialog>
  );
}

function StatusDialog({ person, onClose }: { person: ManagedUser; onClose: () => void }) {
  const activate = person.account_status === 'INACTIVE';
  const change = useServerAction(() => serverApi.updateUser(person.id, { is_active: activate }));
  return (
    <Dialog
      open
      onClose={onClose}
      title={`${activate ? 'Reactivate' : 'Deactivate'} ${person.full_name}?`}
      description={
        activate
          ? 'They can sign in again with their existing password.'
          : 'They will no longer be able to sign in, and lose access straight away. Their reports and history are kept. Open tasks must be reassigned first.'
      }
      submitLabel={activate ? 'Reactivate' : 'Deactivate'}
      submitTone={activate ? 'primary' : 'danger'}
      pending={change.isPending}
      error={change.error}
      onSubmit={() => change.mutate(undefined, { onSuccess: onClose })}
    />
  );
}

function UsersPanel() {
  const { user } = useSession();
  const canManage = hasPermission(user, 'user:manage');
  const [q, setQ] = useState('');
  const [role, setRole] = useState<RoleCode | ''>('');
  const [department, setDepartment] = useState<DepartmentCode | ''>('');
  const [status, setStatus] = useState<'' | 'active' | 'inactive'>('');
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<{ kind: 'create' } | { kind: 'edit' | 'password' | 'status'; person: ManagedUser } | null>(null);
  const users = useManagedUsers({
    q: q.trim() || undefined,
    role: role || undefined,
    department: department || undefined,
    active: status ? status === 'active' : undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const reset =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setOffset(0);
    };

  return (
    <Panel
      title="Users"
      description={canManage ? 'Everyone with an Urban ATC account. Users are deactivated, never deleted, so their history stays attributable.' : `People in ${user.department?.name ?? 'your department'}. Only the central administrator can change accounts.`}
      actions={
        canManage ? (
          <Button variant="primary" onClick={() => setDialog({ kind: 'create' })}>
            <Plus className="size-4" aria-hidden />
            Add user
          </Button>
        ) : undefined
      }
    >
      <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-4">
        <div className="sm:col-span-1">
          <label htmlFor="users-q" className="block text-xs font-medium text-slate-600">
            Search
          </label>
          <input id="users-q" type="search" className={`${inputClass} mt-1`} placeholder="Name, email or employee ID" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        </div>
        <div>
          <label htmlFor="users-role" className="block text-xs font-medium text-slate-600">
            Role
          </label>
          <select id="users-role" className={`${inputClass} mt-1`} value={role} onChange={(e) => reset(setRole)(e.target.value as RoleCode | '')}>
            <option value="">All roles</option>
            {Object.entries(ROLE_LABEL).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </div>
        {user.scope === 'CITY' ? (
          <div>
            <label htmlFor="users-dept" className="block text-xs font-medium text-slate-600">
              Department
            </label>
            <select id="users-dept" className={`${inputClass} mt-1`} value={department} onChange={(e) => reset(setDepartment)(e.target.value as DepartmentCode | '')}>
              <option value="">All departments</option>
              {DEPARTMENTS.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        <div>
          <label htmlFor="users-status" className="block text-xs font-medium text-slate-600">
            Status
          </label>
          <select id="users-status" className={`${inputClass} mt-1`} value={status} onChange={(e) => reset(setStatus)(e.target.value as '' | 'active' | 'inactive')}>
            <option value="">Any</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
        </div>
      </div>

      {users.isPending ? (
        <SkeletonRows rows={5} />
      ) : users.isError ? (
        <ErrorState error={users.error} onRetry={() => users.refetch()} />
      ) : users.data.items.length === 0 ? (
        <EmptyState title="No users match" icon={<Users className="size-5" />} />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
                  <th scope="col" className="px-4 py-2 font-medium">Person</th>
                  <th scope="col" className="px-3 py-2 font-medium">Contact</th>
                  <th scope="col" className="px-3 py-2 font-medium">Role</th>
                  <th scope="col" className="px-3 py-2 font-medium">Department</th>
                  <th scope="col" className="px-3 py-2 font-medium">Status</th>
                  {canManage ? (
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      <span className="sr-only">Actions</span>
                    </th>
                  ) : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.data.items.map((person) => {
                  const self = person.id === user.id;
                  return (
                    <tr key={person.id} className="align-top">
                      <td className="px-4 py-2.5">
                        <span className="font-medium text-slate-900">{person.full_name}</span>
                        {self ? <span className="ml-1.5 text-xs text-slate-500">(you)</span> : null}
                        <span className="block text-xs text-slate-500">{person.employee_id}</span>
                      </td>
                      <td className="px-3 py-2.5 text-xs text-slate-600">
                        {person.email}
                        {person.phone_number ? <span className="block">{person.phone_number}</span> : null}
                      </td>
                      <td className="px-3 py-2.5 text-xs text-slate-700">{person.role.name}</td>
                      <td className="px-3 py-2.5 text-xs text-slate-700">{person.department?.name ?? 'All (city-wide)'}</td>
                      <td className="px-3 py-2.5">
                        <Badge tone={person.account_status === 'ACTIVE' ? 'success' : 'muted'} dot>
                          {humanize(person.account_status)}
                        </Badge>
                        {person.has_password ? null : <span className="mt-1 block text-[11px] text-amber-700">No password set</span>}
                      </td>
                      {canManage ? (
                        <td className="whitespace-nowrap px-3 py-2 text-right">
                          <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setDialog({ kind: 'edit', person })} disabled={self} title={self ? 'Ask another central administrator to change your account' : undefined}>
                            <Pencil className="size-3.5" aria-hidden />
                            Edit
                          </Button>
                          <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setDialog({ kind: 'password', person })} disabled={self} title={self ? 'Use “Change your password” above' : undefined}>
                            <KeyRound className="size-3.5" aria-hidden />
                            Password
                          </Button>
                          <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setDialog({ kind: 'status', person })} disabled={self}>
                            <UserCog className="size-3.5" aria-hidden />
                            {person.account_status === 'ACTIVE' ? 'Deactivate' : 'Reactivate'}
                          </Button>
                        </td>
                      ) : null}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination total={users.data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />
        </>
      )}

      {dialog?.kind === 'create' ? <UserDialog existing={null} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === 'edit' ? <UserDialog existing={dialog.person} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === 'password' ? <ResetPasswordDialog person={dialog.person} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === 'status' ? <StatusDialog person={dialog.person} onClose={() => setDialog(null)} /> : null}
    </Panel>
  );
}

// ------------------------------------------------------------------- department management

function DepartmentDialog({ department, onClose }: { department: ManagedDepartment; onClose: () => void }) {
  const [name, setName] = useState(department.name);
  const [description, setDescription] = useState(department.description ?? '');
  const save = useServerAction(() =>
    serverApi.updateDepartment(department.id, {
      ...(name.trim() !== department.name ? { name: name.trim() } : {}),
      ...(description.trim() !== (department.description ?? '') ? { description: description.trim() || null } : {}),
    }),
  );
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Edit ${department.name}`}
      description={`Code ${department.code} is fixed: the AI agents and the city map use it.`}
      submitLabel="Save"
      submitDisabled={name.trim().length < 2}
      pending={save.isPending}
      error={save.error}
      onSubmit={() => save.mutate(undefined, { onSuccess: onClose })}
    >
      <div className="space-y-3">
        <Field label="Name" htmlFor="d-name">
          <input id="d-name" className={inputClass} value={name} onChange={(e) => setName(e.target.value)} maxLength={100} />
        </Field>
        <Field label="Description" htmlFor="d-desc">
          <textarea id="d-desc" rows={3} className={inputClass} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={1000} />
        </Field>
      </div>
    </Dialog>
  );
}

function DepartmentStatusDialog({ department, onClose }: { department: ManagedDepartment; onClose: () => void }) {
  const activate = !department.is_active;
  const [reason, setReason] = useState('');
  const change = useServerAction(() => serverApi.updateDepartment(department.id, activate ? { is_active: true } : { is_active: false, reason: reason.trim() }));
  const people = department.users.reduce((n, u) => n + u.active, 0);
  return (
    <Dialog
      open
      onClose={onClose}
      title={`${activate ? 'Reactivate' : 'Deactivate'} ${department.name}?`}
      description={
        activate
          ? 'Its staff get their permissions back straight away.'
          : `All ${people} active staff in this department lose their permissions straight away, until it is reactivated. Their records are kept.${department.open_tasks ? ` It has ${department.open_tasks} open task(s).` : ''}`
      }
      submitLabel={activate ? 'Reactivate' : 'Deactivate'}
      submitTone={activate ? 'primary' : 'danger'}
      submitDisabled={!activate && reason.trim().length < 3}
      pending={change.isPending}
      error={change.error}
      onSubmit={() => change.mutate(undefined, { onSuccess: onClose })}
    >
      {activate ? null : (
        <Field label="Reason" htmlFor="d-reason" hint="Recorded in the audit log.">
          <input id="d-reason" className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
        </Field>
      )}
    </Dialog>
  );
}

function DepartmentsPanel() {
  const { user } = useSession();
  const canManage = hasPermission(user, 'department:administer');
  const departments = useManagedDepartments();
  const [dialog, setDialog] = useState<{ kind: 'edit' | 'status'; department: ManagedDepartment } | null>(null);
  return (
    <Panel title="Departments" description={canManage ? 'Rename, describe, deactivate or reactivate a department.' : 'Your department. Only the central administrator can change it.'}>
      {departments.isPending ? (
        <SkeletonRows rows={4} />
      ) : departments.isError ? (
        <ErrorState error={departments.error} onRetry={() => departments.refetch()} />
      ) : (
        <ul className="grid gap-3 p-4 md:grid-cols-2">
          {departments.data.map((d) => (
            <li key={d.id} className="rounded-lg border border-slate-200 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 font-medium text-slate-900">
                    <Building2 className="size-4 text-slate-400" aria-hidden />
                    {d.name}
                  </p>
                  <p className="text-xs text-slate-500">
                    {d.code}
                    {d.name !== departmentName(d.code) ? ` · normally “${departmentName(d.code)}”` : ''}
                  </p>
                </div>
                <Badge tone={d.is_active ? 'success' : 'danger'} dot>
                  {d.is_active ? 'Active' : 'Deactivated'}
                </Badge>
              </div>
              {d.description ? <p className="mt-2 text-sm text-slate-600">{d.description}</p> : null}
              <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
                {(['DEPARTMENT_ADMIN', 'FIELD_WORKER'] as const).map((r) => {
                  const count = d.users.find((u) => u.role === r);
                  return (
                    <div key={r}>
                      <dt className="text-slate-500">{r === 'DEPARTMENT_ADMIN' ? 'Administrators' : 'Field workers'}</dt>
                      <dd className="font-medium text-slate-900">
                        {count?.active ?? 0}
                        {count?.inactive ? <span className="font-normal text-slate-500"> (+{count.inactive} inactive)</span> : null}
                      </dd>
                    </div>
                  );
                })}
                <div>
                  <dt className="text-slate-500">Open tasks</dt>
                  <dd className="font-medium text-slate-900">{d.open_tasks}</dd>
                </div>
              </dl>
              {canManage ? (
                <div className="mt-3 flex gap-2">
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setDialog({ kind: 'edit', department: d })}>
                    <Pencil className="size-3.5" aria-hidden />
                    Edit
                  </Button>
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setDialog({ kind: 'status', department: d })}>
                    <ShieldCheck className="size-3.5" aria-hidden />
                    {d.is_active ? 'Deactivate' : 'Reactivate'}
                  </Button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {dialog?.kind === 'edit' ? <DepartmentDialog department={dialog.department} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === 'status' ? <DepartmentStatusDialog department={dialog.department} onClose={() => setDialog(null)} /> : null}
    </Panel>
  );
}

export function SettingsPage() {
  const { user } = useSession();
  const admin = hasPermission(user, 'department_records:read');
  return (
    <div className="mx-auto max-w-[1200px] space-y-4">
      <PageHeader title="Settings" description="Your account and session, and the people and departments using Urban ATC." />
      <ProfilePanel />
      <div className="grid gap-4 xl:grid-cols-2">
        <PasswordPanel />
        <SessionPanel />
      </div>
      {admin ? (
        <>
          <UsersPanel />
          <DepartmentsPanel />
        </>
      ) : null}
    </div>
  );
}
