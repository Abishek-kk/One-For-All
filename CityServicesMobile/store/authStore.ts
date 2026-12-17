import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import { signIn as signInRequest } from '@/services/authService';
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
        set({
          session: {
            technician: result.technician,
            rememberMe: credentials.rememberMe,
            signedInAt: new Date().toISOString(),
          },
          lastTechnician: result.technician,
        });
        return { ok: true };
      },
      signOut: () => set({ session: null }),
    }),
    {
      name: 'urban-atc-auth',
      storage: createJSONStorage(() => AsyncStorage),
      // "Remember me" decides whether the session survives an app restart.
      partialize: (state) => ({ session: state.session?.rememberMe ? state.session : null }),
    },
  ),
);

export const useIsSignedIn = () => useAuthStore((state) => state.session !== null);
