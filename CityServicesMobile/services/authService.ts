import type { LoginCredentials, LoginResult } from '@/types/auth';

const MOCK_LATENCY_MS = 1200;

/**
 * TEMPORARY mock sign-in. Accepts any non-empty credentials after a short delay.
 * Replace the body with the real authentication call; callers depend only on the
 * `LoginResult` contract, so the UI will not need to change.
 */
export async function signIn({ employeeId }: LoginCredentials): Promise<LoginResult> {
  await new Promise((resolve) => setTimeout(resolve, MOCK_LATENCY_MS));
  return { ok: true, technician: { employeeId } };
}
