import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import { signIn as signInRequest } from '@/services/authService';
import { isServerConfigured } from '@/services/server/config';
import { serverCredentials } from '@/services/server/credentials';
import type { LoginCredentials, Session } from '@/types/auth';
import type { Technician } from '@/types/technician';

interface AuthState {
  session: Session | null;
  /**
   * The most recent technician, kept for the brief moment after sign-out while
   * authenticated screens unmount. Never persisted.
   */
  lastTechnician: Technician | null;
  signIn: (credentials: LoginCredentials) => Promise<{ ok: true } | { ok: false; message: string }>;
  signOut: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      session: null,
      lastTechnician: null,
      signIn: async (credentials) => {
        const result = await signInRequest(credentials);
        if (!result.ok) return result;
        serverCredentials.set(result.server?.credentials ?? null);
        set({
          session: {
            technician: result.technician,
            rememberMe: credentials.rememberMe,
            signedInAt: new Date().toISOString(),
            server: result.server ?? null,
          },
          lastTechnician: result.technician,
        });
        return { ok: true };
      },
      signOut: () => {
        set({ session: null });
        serverCredentials.set(null);
      },
    }),
    {
      name: 'urban-atc-auth',
      storage: createJSONStorage(() => AsyncStorage),
      // "Remember me" decides whether the session (with its server tokens) survives a restart.
      partialize: (state) => ({ session: state.session?.rememberMe ? state.session : null }),
    },
  ),
);

export const useIsSignedIn = () => useAuthStore((state) => state.session !== null);

// Keep the server tokens and the session in step: refreshed tokens are stored with the
// session, and a session that can no longer be refreshed ends.
serverCredentials.subscribe((credentials) => {
  const { session } = useAuthStore.getState();
  if (!session?.server) return;
  if (credentials === null) {
    useAuthStore.setState({ session: null });
  } else if (credentials !== session.server.credentials) {
    useAuthStore.setState({
      session: { ...session, server: { ...session.server, credentials } },
    });
  }
});

function restoreCredentials({ session }: AuthState) {
  // A remembered demo session cannot call the server: sign in again to get server tokens.
  if (isServerConfigured && session && !session.server) {
    useAuthStore.setState({ session: null });
    return;
  }
  serverCredentials.set(session?.server?.credentials ?? null);
}

useAuthStore.persist.onFinishHydration(restoreCredentials);
if (useAuthStore.persist.hasHydrated()) restoreCredentials(useAuthStore.getState());
