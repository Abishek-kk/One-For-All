/**
 * Sign-in against the Urban ATC server itself (no external identity provider): POST
 * /auth/login with the work email or employee ID and password returns an access token and a
 * refresh token. The server then maps the token to the account, role and department stored in
 * PostgreSQL on every request.
 */
import { config } from '@/config';

import { ApiError } from './apiError';

export interface Credentials {
  idToken: string;
  refreshToken: string;
  /** Epoch milliseconds. */
  expiresAt: number;
}

const TIMEOUT_MS = 15_000;

/** The server rejected the credentials or the session. */
export class AuthRejectedError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = 'AuthRejectedError';
    this.code = code;
  }
}

interface TokenBody {
  id_token: string;
  refresh_token: string;
  expires_in: number;
}

async function post(path: string, body: unknown): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetch(`${config.apiBaseUrl}${config.apiPrefix}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } catch {
    throw new ApiError('network', 'Could not reach the Urban ATC server. Check that it is running.');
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

function toCredentials(body: TokenBody): Credentials {
  return { idToken: body.id_token, refreshToken: body.refresh_token, expiresAt: Date.now() + Number(body.expires_in) * 1000 };
}

export async function signInWithPassword(identifier: string, password: string): Promise<Credentials> {
  const response = await post('/auth/login', { identifier, password });
  if (!response.ok) {
    const { code, message } = await errorOf(response);
    if (response.status === 401 || response.status === 403) {
      throw new AuthRejectedError(code, message ?? 'Email, employee ID or password is incorrect.');
    }
    if (response.status === 502 || response.status === 504) {
      throw new ApiError('network', 'The Urban ATC server is not running. Start the backend and try again.');
    }
    throw new ApiError('server', message ?? 'Unable to sign in right now. Try again.');
  }
  return toCredentials((await response.json()) as TokenBody);
}

export async function refreshIdToken(refreshToken: string): Promise<Credentials> {
  const response = await post('/auth/refresh', { refresh_token: refreshToken });
  if (!response.ok) {
    const { code } = await errorOf(response);
    throw new AuthRejectedError(code, 'Your session has expired. Sign in again.');
  }
  return toCredentials((await response.json()) as TokenBody);
}
