import { api } from '@/services/api';
import type { LoginCredentials, LoginResult } from '@/types/auth';

/**
 * Sign-in entry point. Currently backed by the mock API; swap in Firebase
 * Authentication here without changing the login screen or auth store.
 */
export function signIn(credentials: LoginCredentials): Promise<LoginResult> {
  return api.auth.signIn(credentials);
}
