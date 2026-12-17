export type ApiErrorCode =
  | 'not_found'
  | 'forbidden'
  | 'invalid_state'
  | 'network'
  /** Signed out of the Urban ATC server, or the session expired. */
  | 'unauthorized'
  /** The feature needs the Urban ATC server and the app is not connected to one. */
  | 'not_configured'
  /** The server failed or is not ready. */
  | 'server';

export class ApiError extends Error {
  constructor(
    public readonly code: ApiErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
