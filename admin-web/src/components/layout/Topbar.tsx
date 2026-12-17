import { Bell, ChevronDown, LogOut, Menu } from 'lucide-react';
import { useCallback, useRef, useState } from 'react';

import { useAuth, useSession } from '@/auth/useAuth';
import { useServerReadiness } from '@/data/dashboard';
import { initials } from '@/lib/format';
import { useDismiss } from '@/lib/useDismiss';

function ServerStatus() {
  const { mode } = useSession();
  const readiness = useServerReadiness();
  if (mode === 'demo') return null;

  let tone = 'bg-slate-400';
  let label = 'Checking server';
  if (readiness.isError) {
    tone = 'bg-red-600';
    label = 'Server unreachable';
  } else if (readiness.data) {
    const ok = readiness.data.status === 'ready';
    tone = ok ? 'bg-emerald-600' : 'bg-amber-500';
    label = ok ? 'Server connected' : 'Database unavailable';
  }
  return (
    <span className="hidden items-center gap-2 rounded-md border border-slate-200 px-2.5 py-1 text-xs text-slate-600 sm:inline-flex" role="status">
      <span aria-hidden className={`size-2 rounded-full ${tone}`} />
      {label}
    </span>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label="Notifications"
        className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
      >
        <Bell className="size-5" strokeWidth={1.75} />
      </button>
      {open ? (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-lg border border-slate-200 bg-white shadow-lg">
          <div className="border-b border-slate-100 px-4 py-3 text-sm font-semibold text-slate-900">Notifications</div>
          <div className="px-4 py-6 text-center">
            <p className="text-sm font-medium text-slate-800">Not connected yet</p>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              The Urban ATC server stores notifications but has no endpoint to read them yet. They will appear here once it does.
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ProfileMenu() {
  const { user, mode } = useSession();
  const { signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="flex items-center gap-2.5 rounded-md py-1 pl-1 pr-2 hover:bg-slate-100"
      >
        <span aria-hidden className="flex size-8 items-center justify-center rounded-full bg-brand-700 text-xs font-semibold text-white">
          {initials(user.fullName)}
        </span>
        <span className="hidden text-left leading-tight md:block">
          <span className="block text-sm font-medium text-slate-900">{user.fullName}</span>
          <span className="block text-xs text-slate-500">{user.roleName}</span>
        </span>
        <ChevronDown className="hidden size-4 text-slate-400 md:block" aria-hidden />
      </button>
      {open ? (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-72 rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
          <div className="border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-semibold text-slate-900">{user.fullName}</p>
            <p className="truncate text-xs text-slate-500">{user.email}</p>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              <dt className="text-slate-500">Role</dt>
              <dd className="text-slate-800">{user.roleName}</dd>
              <dt className="text-slate-500">Department</dt>
              <dd className="text-slate-800">{user.department?.name ?? 'All (city-wide)'}</dd>
              <dt className="text-slate-500">Employee ID</dt>
              <dd className="font-mono text-slate-800">{user.employeeId}</dd>
              <dt className="text-slate-500">Data</dt>
              <dd className="text-slate-800">{mode === 'demo' ? 'Demo preview' : 'Urban ATC server'}</dd>
            </dl>
          </div>
          <button
            type="button"
            role="menuitem"
            onClick={() => signOut()}
            className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="size-4" aria-hidden /> Sign out
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function Topbar({ title, onMenu }: { title: string; onMenu: () => void }) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onMenu}
        className="-ml-1 rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
        aria-label="Open navigation"
        aria-controls="mobile-navigation"
      >
        <Menu className="size-5" />
      </button>
      <h1 className="min-w-0 flex-1 truncate text-base font-semibold text-slate-900">{title}</h1>
      <ServerStatus />
      <Notifications />
      <span aria-hidden className="h-6 w-px bg-slate-200" />
      <ProfileMenu />
    </header>
  );
}

