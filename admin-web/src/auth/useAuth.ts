import { useContext } from 'react';

import type { Permission } from '@/api/types';

import { AuthContext } from './AuthContext';
import type { AdminUser, SessionMode } from './types';

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>.');
  return context;
}

/** The signed-in administrator. Only for components rendered behind <RequireAuth>. */
export function useSession(): { user: AdminUser; mode: SessionMode } {
  const { state } = useAuth();
  if (state.status !== 'signed_in') throw new Error('useSession needs a signed-in administrator.');
  return { user: state.user, mode: state.mode };
}

export function hasPermission(user: AdminUser, permission?: Permission): boolean {
  return !permission || user.permissions.includes(permission);
}
