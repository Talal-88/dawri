import { t as defaultT, type TFunction } from '../i18n';

/** Human wording for an estimated wait in minutes, in the current language. */
export function formatWait(minutes: number | null | undefined, t: TFunction = defaultT): string {
  if (minutes === null || minutes === undefined) return '-';
  if (minutes <= 0) return t('wait.none');
  if (minutes < 60) return t('wait.minutes', { count: minutes });
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0
    ? t('wait.hours', { count: hours })
    : t('wait.hoursMinutes', { hours, minutes: rest });
}

export function formatPeople(count: number, t: TFunction = defaultT): string {
  return t('wait.people', { count });
}
