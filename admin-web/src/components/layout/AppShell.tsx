import { FlaskConical } from 'lucide-react';
import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';

import { useSession } from '@/auth/useAuth';
import { NAV_ITEMS } from '@/navigation';

import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';

/** Shown on every page of a demo session, so demo data is never mistaken for real data. */
function DemoBanner() {
  return (
    <div role="note" className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900 sm:px-6">
      <FlaskConical className="size-4 shrink-0" aria-hidden />
      <span>
        <strong className="font-semibold">Demo preview.</strong> Every figure and record shown is invented sample data, not from the Urban ATC server.
      </span>
    </div>
  );
}

export function AppShell() {
  const { mode } = useSession();
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const current = NAV_ITEMS.find((item) => pathname.startsWith(item.path));

  return (
    <div className="min-h-dvh">
      <a href="#main" className="sr-only z-50 rounded bg-white px-3 py-2 focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        Skip to content
      </a>
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="flex min-h-dvh flex-col lg:pl-64">
        <Topbar title={current?.label ?? 'Urban ATC'} onMenu={() => setMenuOpen(true)} />
        {mode === 'demo' ? <DemoBanner /> : null}
        <main id="main" className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
