import { createContext } from 'react';

import type { AuthState, SignInResult } from './types';

export interface AuthContextValue {
  state: AuthState;
  signIn: (email: string, password: string) => Promise<SignInResult>;
  startDemo: () => void;
  retryRestore: () => void;
  signOut: (notice?: string) => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);
