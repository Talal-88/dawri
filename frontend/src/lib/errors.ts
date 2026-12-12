import { ApiError } from '../api/client';

interface ValidationDetail {
  loc?: unknown[];
  msg?: string;
}

/** A message for the user from any error, including the field errors of a 422 response. */
export function describeError(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Could not reach the server. Try again.';
  if (error.code === 'validation_error' && Array.isArray(error.details)) {
    const parts = (error.details as ValidationDetail[]).map((detail) => {
      const field = detail.loc?.filter((part) => part !== 'body').join('.') ?? '';
      const message = (detail.msg ?? 'invalid').replace(/^Value error, /, '');
      return field ? `${field}: ${message}` : message;
    });
    return parts.join('; ') || error.message;
  }
  return error.message;
}
