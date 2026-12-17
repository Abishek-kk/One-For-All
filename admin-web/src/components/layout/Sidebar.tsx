import { Lock, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';

import { hasPermission, useSession } from '@/auth/useAuth';
import { Logo } from '@/components/ui/Logo';
import { NAV_ITEMS } from '@/navigation';

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useSession();
  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-4">
      <ul className="space-y-0.5">
        {NAV_ITEMS.map((item) => {
          const allowed = hasPermission(user, item.permission);
          return (
            <li key={item.path}>
              <NavLink
                to={item.path}
                onClick={onNavigate}
                className={({ isActive }) =>
                  `group relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                    isActive ? 'bg-white/10 font-medium text-white' : 'text-brand-100/75 hover:bg-white/5 hover:text-white'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span aria-hidden className={`absolute -left-3 h-5 w-0.5 rounded-r ${isActive ? 'bg-sky-300' : 'bg-transparent'}`} />
                    <item.icon className="size-4 shrink-0" aria-hidden strokeWidth={1.75} />
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    {allowed ? null : <Lock className="size-3.5 text-brand-100/40" aria-label="Not included in your role" />}
                  </>
                )}
              </NavLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function DepartmentCard() {
  const { user } = useSession();
  return (
    <div className="m-3 rounded-md border border-white/10 bg-white/5 px-3 py-2.5">
      <p className="text-[11px] font-medium uppercase tracking-wider text-brand-100/50">Access scope</p>
      <p className="mt-0.5 text-sm font-medium text-white">{user.department?.name ?? 'All departments'}</p>
      <p className="text-xs text-brand-100/60">{user.scope === 'CITY' ? 'City-wide · Central administration' : 'Department administration'}</p>
    </div>
  );
}

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <>
      {/* Desktop */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-brand-900 lg:flex">
        <div className="flex h-16 items-center border-b border-white/10 px-5">
          <Logo inverse />
        </div>
        <NavList />
        <DepartmentCard />
      </aside>

      {/* Tablet and mobile: drawer */}
      <div className={`fixed inset-0 z-40 lg:hidden ${open ? '' : 'pointer-events-none'}`} aria-hidden={!open}>
        <div className={`absolute inset-0 bg-slate-950/40 transition-opacity ${open ? 'opacity-100' : 'opacity-0'}`} onClick={onClose} />
        <aside
          id="mobile-navigation"
          inert={!open}
          className={`absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-brand-900 shadow-xl transition-transform duration-200 ${open ? 'translate-x-0' : '-translate-x-full'}`}
        >
          <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
            <Logo inverse />
            <button type="button" onClick={onClose} className="rounded-md p-1.5 text-brand-100/80 hover:bg-white/10 hover:text-white" aria-label="Close navigation">
              <X className="size-5" />
            </button>
          </div>
          <NavList onNavigate={onClose} />
          <DepartmentCard />
        </aside>
      </div>
    </>
  );
}
