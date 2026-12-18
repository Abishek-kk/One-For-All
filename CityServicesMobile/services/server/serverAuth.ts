/**
 * Sign-in against the Urban ATC server itself (no external identity provider): POST
 * /auth/login with the work email or employee ID and password returns an access token and a
 * refresh token. The access token is sent as `Authorization: Bearer <token>`.
 */
import { ApiError } from '@/services/apiError';
import type { ServerCredentials } from '@/types/auth';

import { API_PREFIX, serverConfig } from './config';

const TIMEOUT_MS = 15_000;

/** The server rejected the credentials or the session. */
export class AuthRejectedError extends Error {
  constructor(
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'AuthRejectedError';
  }
}

interface TokenBody {
  id_token: string;
  refresh_token: string;
  expires_in: number;
}

async function post(path: string, body: unknown): Promise<Response> {
  if (!serverConfig.apiUrl) {
    throw new ApiError('not_configured', 'The Urban ATC server is not configured in this build.');
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetch(`${serverConfig.apiUrl}${API_PREFIX}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } catch {
    throw new ApiError('network', 'Could not reach the Urban ATC server. Check your connection.');
  } finally {
    clearTimeout(timer);
  }
}

async function errorOf(response: Response): Promise<{ code: string; message: string | null }> {
  try {
    const body = (await response.json()) as { error?: { code?: string; message?: string } };
    return { code: body.error?.code ?? '', message: body.error?.message ?? null };
  } catch {
    return { code: '', message: null };
  }
}

function toCredentials(body: TokenBody): ServerCredentials {
  return {
    idToken: body.id_token,
    refreshToken: body.refresh_token,
    expiresAt: Date.now() + Number(body.expires_in) * 1000,
  };
}

export async function signInWithPassword(
  identifier: string,
  password: string,
): Promise<ServerCredentials> {
  const response = await post('/auth/login', { identifier, password });
  if (!response.ok) {
    const { code, message } = await errorOf(response);
    if (response.status === 401 || response.status === 403) {
      throw new AuthRejectedError(code, message ?? 'Email, employee ID or password is incorrect.');
    }
    throw new ApiError('server', message ?? 'Unable to sign in right now. Try again.');
  }
  return toCredentials((await response.json()) as TokenBody);
}

export async function refreshIdToken(refreshToken: string): Promise<ServerCredentials> {
  const response = await post('/auth/refresh', { refresh_token: refreshToken });
  if (!response.ok) {
    const { code } = await errorOf(response);
    throw new AuthRejectedError(code, 'Your session has expired. Sign in again.');
  }
  return toCredentials((await response.json()) as TokenBody);
}
