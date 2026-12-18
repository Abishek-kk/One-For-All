/**
 * Authenticated requests to the Urban ATC server. Every call sends the server-issued access token,
 * refreshes it shortly before it expires, and retries once on `401 token_expired`, as the
 * server's README asks. Server errors become ApiError with the server's own message.
 */
import { ApiError, type ApiErrorCode } from '@/services/apiError';
import type { ServerCredentials } from '@/types/auth';

import { API_PREFIX, serverConfig } from './config';
import { serverCredentials } from './credentials';
import { AuthRejectedError, refreshIdToken } from './serverAuth';

const DEFAULT_TIMEOUT_MS = 20_000;
const REFRESH_MARGIN_MS = 60_000;

let refreshing: Promise<ServerCredentials> | null = null;

async function idToken(forceRefresh = false): Promise<string> {
  const current = serverCredentials.get();
  if (!current) {
    throw new ApiError('unauthorized', 'Sign in again to connect to the Urban ATC server.');
  }
  if (!forceRefresh && current.expiresAt - REFRESH_MARGIN_MS > Date.now()) {
    return current.idToken;
  }
  refreshing ??= refreshIdToken(current.refreshToken)
    .then((next) => {
      serverCredentials.set(next);
      return next;
    })
    .catch((error: unknown) => {
      if (error instanceof AuthRejectedError) {
        serverCredentials.set(null); // the auth store signs out
        throw new ApiError('unauthorized', error.message);
      }
      throw error;
    })
    .finally(() => {
      refreshing = null;
    });
  return (await refreshing).idToken;
}

export interface RequestOptions {
  method?: 'GET' | 'POST';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined>;
  timeoutMs?: number;
  /** Use this token instead of the stored one (while signing in). */
  token?: string;
}

function url(path: string, query: RequestOptions['query']): string {
  if (!serverConfig.apiUrl) {
    throw new ApiError('not_configured', 'This build is not connected to the Urban ATC server.');
  }
  const params = Object.entries(query ?? {})
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return `${serverConfig.apiUrl}${API_PREFIX}${path}${params ? `?${params}` : ''}`;
}

async function send(path: string, options: RequestOptions, token: string): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  try {
    return await fetch(url(path, options.query), {
      method: options.method ?? 'GET',
      headers: {
        Accept: 'application/json',
        Authorization: `Bearer ${token}`,
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      'network',
      controller.signal.aborted
        ? 'The Urban ATC server did not answer in time. Try again.'
        : 'Could not reach the Urban ATC server. Check your connection.',
    );
  } finally {
    clearTimeout(timer);
  }
}

interface ServerError {
  code: string;
  message: string;
}

async function readError(response: Response): Promise<ServerError> {
  try {
    const body = (await response.json()) as { error?: Partial<ServerError> };
    return { code: body.error?.code ?? '', message: body.error?.message ?? '' };
  } catch {
    return { code: '', message: '' };
  }
}

const STATUS_ERRORS: Record<number, [ApiErrorCode, string]> = {
  401: ['unauthorized', 'Sign in again to connect to the Urban ATC server.'],
  403: ['forbidden', 'Your account does not have access to this.'],
  404: ['not_found', 'This record was not found on the Urban ATC server.'],
  409: ['invalid_state', 'This change conflicts with the current state. Refresh and try again.'],
  422: ['invalid_state', 'Some details were not accepted by the Urban ATC server.'],
  503: ['server', 'The Urban ATC server is not ready. Try again later.'],
};

function toApiError(status: number, error: ServerError): ApiError {
  const [code, fallback] = STATUS_ERRORS[status] ?? [
    'server',
    'The Urban ATC server could not complete the request.',
  ];
  return new ApiError(code, error.message || fallback);
}

export async function serverRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let response = await send(path, options, options.token ?? (await idToken()));
  if (response.status === 401 && !options.token) {
    const error = await readError(response);
    if (error.code !== 'token_expired') throw toApiError(401, error);
    response = await send(path, options, await idToken(true));
  }
  if (!response.ok) throw toApiError(response.status, await readError(response));
  return (await response.json()) as T;
}
