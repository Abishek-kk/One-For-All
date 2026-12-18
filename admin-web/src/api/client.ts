/**
 * Authenticated requests to the Urban ATC server. Sends the server-issued access token, refreshes it
 * shortly before it expires, and retries once on `401 token_expired`, as the backend README
 * asks. Server errors become ApiError carrying the server's own message and code.
 */
import { config } from '@/config';

import { ApiError, type ApiErrorCode } from './apiError';
import { credentialStore } from './credentials';
import { AuthRejectedError, refreshIdToken, type Credentials } from './serverAuth';

const DEFAULT_TIMEOUT_MS = 20_000;
const REFRESH_MARGIN_MS = 60_000;

let refreshing: Promise<Credentials> | null = null;

async function idToken(forceRefresh = false): Promise<string> {
  const current = credentialStore.get();
  if (!current) throw new ApiError('unauthorized', 'Sign in to continue.', 401);
  if (!forceRefresh && current.expiresAt - REFRESH_MARGIN_MS > Date.now()) return current.idToken;
  refreshing ??= refreshIdToken(current.refreshToken)
    .then((next) => {
      credentialStore.set(next);
      return next;
    })
    .catch((error: unknown) => {
      if (error instanceof AuthRejectedError) {
        credentialStore.set(null); // the auth provider signs out
        throw new ApiError('unauthorized', error.message, 401);
      }
      throw error;
    })
    .finally(() => {
      refreshing = null;
    });
  return (await refreshing).idToken;
}

export type QueryValue = string | number | boolean | undefined | readonly (string | number)[];

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH';
  body?: unknown;
  /** Arrays repeat the key (`?status=A&status=B`), as the FastAPI list filters expect. */
  query?: Record<string, QueryValue>;
  timeoutMs?: number;
  /** Use this token instead of the stored one (while signing in). */
  token?: string;
  /** Send no Authorization header (health checks). */
  anonymous?: boolean;
  /** Error statuses whose JSON body is still the answer (readiness: 503 not_ready). */
  acceptStatus?: readonly number[];
  signal?: AbortSignal;
}

function url(path: string, query: RequestOptions['query']): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined) continue;
    if (Array.isArray(value)) value.forEach((item) => params.append(key, String(item)));
    else params.append(key, String(value));
  }
  const search = params.toString();
  return `${config.apiBaseUrl}${config.apiPrefix}${path}${search ? `?${search}` : ''}`;
}

async function send(path: string, options: RequestOptions, token: string | null): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort);
  try {
    return await fetch(url(path, options.query), {
      method: options.method ?? 'GET',
      headers: {
        Accept: 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });
  } catch {
    throw new ApiError(
      'network',
      controller.signal.aborted && !options.signal?.aborted
        ? 'The Urban ATC server did not answer in time.'
        : 'Could not reach the Urban ATC server. Check that it is running.',
    );
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', onAbort);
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
  401: ['unauthorized', 'Your session has ended. Sign in again.'],
  403: ['forbidden', 'Your account does not have access to this.'],
  404: ['not_found', 'This was not found on the Urban ATC server.'],
  409: ['invalid_state', 'This change conflicts with the current state. Refresh and try again.'],
  422: ['invalid_state', 'The Urban ATC server did not accept the request.'],
  503: ['server', 'The Urban ATC server is not ready. Try again shortly.'],
};

function toApiError(status: number, error: ServerError): ApiError {
  // A 5xx without the API's JSON error body comes from a proxy: the server is not reachable.
  const unreachable = status >= 500 && status !== 503 && !error.code;
  const [code, fallback] = STATUS_ERRORS[status] ?? [
    unreachable ? 'network' : 'server',
    unreachable
      ? 'Could not reach the Urban ATC server. Check that it is running.'
      : 'The Urban ATC server could not complete the request.',
  ];
  return new ApiError(code, error.message || fallback, status, error.code || undefined);
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = options.anonymous ? null : (options.token ?? (await idToken()));
  let response = await send(path, options, token);
  if (response.status === 401 && !options.token && !options.anonymous) {
    const error = await readError(response);
    if (error.code !== 'token_expired') {
      credentialStore.set(null);
      throw toApiError(401, error);
    }
    response = await send(path, options, await idToken(true));
  }
  if (!response.ok && !options.acceptStatus?.includes(response.status)) {
    throw toApiError(response.status, await readError(response));
  }
  // 204 No Content (e.g. a password change) has no body to read.
  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError('server', 'The Urban ATC server sent a response the console cannot read.', response.status);
  }
}
