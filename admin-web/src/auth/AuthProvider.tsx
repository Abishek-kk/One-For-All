import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';

import { ApiError } from '@/api/apiError';
import { credentialStore } from '@/api/credentials';
import { FirebaseAuthError, signInWithPassword } from '@/api/firebaseAuth';
import { demoAdmin } from '@/demo/demoData';

import { AuthContext } from './AuthContext';
import { accessMessage, loadAdminUser } from './adminAccess';
import type { AuthState, SignInResult } from './types';

const DEMO_KEY = 'urban-atc-admin.demo';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<AuthState>(() => {
    if (sessionStorage.getItem(DEMO_KEY) === '1') return { status: 'signed_in', mode: 'demo', user: demoAdmin };
    return credentialStore.get() ? { status: 'restoring' } : { status: 'signed_out' };
  });

  const signOut = useCallback(
    (notice?: string) => {
      sessionStorage.removeItem(DEMO_KEY);
      credentialStore.set(null);
      queryClient.clear();
      setState({ status: 'signed_out', notice, explicit: true });
    },
    [queryClient],
  );

  // Restore a session kept in this tab: the profile is always re-read from the server.
  useEffect(() => {
    if (state.status !== 'restoring') return;
    let cancelled = false;
    loadAdminUser()
      .then((user) => {
        if (!cancelled) setState({ status: 'signed_in', mode: 'live', user });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        const denied = accessMessage(error);
        if (denied !== null || !(error instanceof ApiError) || error.code === 'not_configured') {
          credentialStore.set(null);
          setState({ status: 'signed_out', notice: denied ?? 'Sign in to continue.' });
          return;
        }
        // Server unreachable or not ready: keep the session, so a retry can resume it.
        setState({ status: 'unavailable', message: error.message });
      });
    return () => {
      cancelled = true;
    };
  }, [state.status]);

  // Tokens cleared by the API client (refresh failed, 401): end the session.
  useEffect(
    () =>
      credentialStore.subscribe((next) => {
        if (next === null) {
          setState((current) =>
            current.status === 'signed_in' && current.mode === 'live'
              ? { status: 'signed_out', notice: 'Your session has ended. Sign in again.' }
              : current,
          );
        }
      }),
    [],
  );

  const signIn = useCallback(async (email: string, password: string): Promise<SignInResult> => {
    let credentials;
    try {
      credentials = await signInWithPassword(email.trim().toLowerCase(), password);
    } catch (error) {
      if (error instanceof FirebaseAuthError || error instanceof ApiError) {
        return { ok: false, message: error.message };
      }
      throw error;
    }
    try {
      const user = await loadAdminUser(credentials.idToken);
      sessionStorage.removeItem(DEMO_KEY);
      credentialStore.set(credentials);
      setState({ status: 'signed_in', mode: 'live', user });
      return { ok: true };
    } catch (error) {
      // e.g. 403 account_not_provisioned: the server's own message says what to do.
      const message = accessMessage(error) ?? (error instanceof ApiError ? error.message : null);
      if (message) return { ok: false, message };
      throw error;
    }
  }, []);

  const startDemo = useCallback(() => {
    credentialStore.set(null);
    queryClient.clear();
    sessionStorage.setItem(DEMO_KEY, '1');
    setState({ status: 'signed_in', mode: 'demo', user: demoAdmin });
  }, [queryClient]);

  const retryRestore = useCallback(() => {
    setState(credentialStore.get() ? { status: 'restoring' } : { status: 'signed_out' });
  }, []);

  const value = useMemo(
    () => ({ state, signIn, startDemo, signOut, retryRestore }),
    [state, signIn, startDemo, signOut, retryRestore],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
