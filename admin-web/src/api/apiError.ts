export type ApiErrorCode =
  | 'not_found'
  | 'forbidden'
  | 'invalid_state'
  | 'network'
  /** Signed out of the Urban ATC server, or the session expired. */
  | 'unauthorized'
  /** The console is not connected to a server. */
  | 'not_configured'
  /** The server failed or is not ready (database or Firebase unavailable). */
  | 'server';

/** A failed request. `serverCode` is the backend's own error code (e.g. not_prioritised). */
export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status?: number;
  readonly serverCode?: string;

  constructor(code: ApiErrorCode, message: string, status?: number, serverCode?: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.serverCode = serverCode;
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return 'Something went wrong. Try again.';
}
