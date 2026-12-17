import { PlugZap, RotateCw } from 'lucide-react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import { LogoMark } from '@/components/ui/Logo';
import { Spinner } from '@/components/ui/States';

import { useAuth } from './useAuth';

export function RequireAuth() {
  const { state, retryRestore, signOut } = useAuth();
  const location = useLocation();

  if (state.status === 'restoring') {
    return (
      <div role="status" className="flex min-h-dvh flex-col items-center justify-center gap-4 text-sm text-slate-500">
        <LogoMark size="lg" />
        <span className="flex items-center gap-2">
          <Spinner /> Restoring your session…
        </span>
      </div>
    );
  }
  if (state.status === 'unavailable') {
    return (
      <div className="flex min-h-dvh items-center justify-center px-4">
        <div role="alert" className="w-full max-w-sm rounded-lg border border-slate-200 bg-white p-6 text-center shadow-xs">
          <span className="mx-auto flex size-10 items-center justify-center rounded-full bg-red-50 text-red-700">
            <PlugZap className="size-5" aria-hidden />
          </span>
          <h1 className="mt-3 text-base font-semibold text-slate-900">Cannot reach the Urban ATC server</h1>
          <p className="mt-1 text-sm text-slate-500">{state.message} Your session is kept: retry once the server is back.</p>
          <div className="mt-5 flex justify-center gap-2">
            <Button variant="primary" onClick={retryRestore}>
              <RotateCw className="size-4" aria-hidden /> Retry
            </Button>
            <Button onClick={() => signOut()}>Sign out</Button>
          </div>
        </div>
      </div>
    );
  }
  if (state.status === 'signed_out') {
    return <Navigate to="/login" replace state={state.explicit ? null : { from: location.pathname }} />;
  }
  return <Outlet />;
}
