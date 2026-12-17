export type ApiErrorCode = 'not_found' | 'forbidden' | 'invalid_state' | 'network';

export class ApiError extends Error {
  constructor(
    public readonly code: ApiErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
