/**
 * Firebase Authentication over its REST API (email and password), so the app needs no
 * Firebase SDK. The server verifies the ID token and maps it to the Urban ATC account.
 */
import { ApiError } from '@/services/apiError';
import type { ServerCredentials } from '@/types/auth';

import { serverConfig } from './config';

const SIGN_IN_URL = 'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword';
const REFRESH_URL = 'https://securetoken.googleapis.com/v1/token';
const TIMEOUT_MS = 15_000;

const SIGN_IN_MESSAGES: Record<string, string> = {
  INVALID_LOGIN_CREDENTIALS: 'Email or password is incorrect.',
  EMAIL_NOT_FOUND: 'Email or password is incorrect.',
  INVALID_PASSWORD: 'Email or password is incorrect.',
  INVALID_EMAIL: 'Enter a valid work email.',
  USER_DISABLED: 'This account has been disabled. Contact your supervisor.',
  TOO_MANY_ATTEMPTS_TRY_LATER: 'Too many attempts. Wait a few minutes and try again.',
};

/** Firebase answered with an error: wrong credentials, disabled account, revoked session. */
export class FirebaseAuthError extends Error {
  constructor(
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'FirebaseAuthError';
  }
}

function apiKey(): string {
  if (!serverConfig.firebaseApiKey) {
    throw new ApiError('not_configured', 'Sign-in is not configured in this build.');
  }
  return encodeURIComponent(serverConfig.firebaseApiKey);
}

async function post(url: string, contentType: string, body: string): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': contentType },
      body,
      signal: controller.signal,
    });
  } catch {
    throw new ApiError('network', 'Could not reach the sign-in service. Check your connection.');
  } finally {
    clearTimeout(timer);
  }
}

/** "TOO_MANY_ATTEMPTS_TRY_LATER : Access to this account..." -> "TOO_MANY_ATTEMPTS_TRY_LATER" */
async function errorCode(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { error?: { message?: string } };
    return (body.error?.message ?? '').split(' ')[0];
  } catch {
    return '';
  }
}

export async function signInWithPassword(
  email: string,
  password: string,
): Promise<ServerCredentials> {
  const response = await post(
    `${SIGN_IN_URL}?key=${apiKey()}`,
    'application/json',
    JSON.stringify({ email, password, returnSecureToken: true }),
  );
  if (!response.ok) {
    const code = await errorCode(response);
    throw new FirebaseAuthError(
      code,
      SIGN_IN_MESSAGES[code] ?? 'Unable to sign in right now. Try again.',
    );
  }
  const body = (await response.json()) as {
    idToken: string;
    refreshToken: string;
    expiresIn: string;
  };
  return {
    idToken: body.idToken,
    refreshToken: body.refreshToken,
    expiresAt: Date.now() + Number(body.expiresIn) * 1000,
  };
}

export async function refreshIdToken(refreshToken: string): Promise<ServerCredentials> {
  const response = await post(
    `${REFRESH_URL}?key=${apiKey()}`,
    'application/x-www-form-urlencoded',
    `grant_type=refresh_token&refresh_token=${encodeURIComponent(refreshToken)}`,
  );
  if (!response.ok) {
    throw new FirebaseAuthError(
      await errorCode(response),
      'Your session has expired. Sign in again.',
    );
  }
  const body = (await response.json()) as {
    id_token: string;
    refresh_token: string;
    expires_in: string;
  };
  return {
    idToken: body.id_token,
    refreshToken: body.refresh_token,
    expiresAt: Date.now() + Number(body.expires_in) * 1000,
  };
}
