import { ApiError } from '../api/client';
import type { TFunction } from './index';

/** A customer-facing message for an API error: known codes are translated. */
export function errorMessage(error: unknown, t: TFunction): string {
  if (!(error instanceof ApiError)) return t('common.offline');
  return t(`errors.${error.code}`, { defaultValue: error.message });
}
