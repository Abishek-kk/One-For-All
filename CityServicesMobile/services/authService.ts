import { api } from '@/services/api';
import type { LoginCredentials, LoginResult } from '@/types/auth';

/**
 * Sign-in entry point. Backed by the mock API, or by the Urban ATC server's own sign-in when
 * EXPO_PUBLIC_API_URL is set, without changing the login screen or auth store.
 */
export function signIn(credentials: LoginCredentials): Promise<LoginResult> {
  return api.auth.signIn(credentials);
}
