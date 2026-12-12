import { useBackendStatus } from '../hooks/useBackendStatus';
import { useTranslation } from '../i18n/useTranslation';

export function BackendStatus() {
  const status = useBackendStatus();
  const { t } = useTranslation();

  const label =
    status.state === 'loading'
      ? t('home.checking')
      : status.state === 'online'
        ? t('home.online', { version: status.version })
        : t('home.serverOffline');

  const dot =
    status.state === 'online'
      ? 'bg-emerald-500'
      : status.state === 'offline'
        ? 'bg-red-500'
        : 'bg-slate-400';

  return (
    <p role="status" className="inline-flex items-center gap-2 text-sm text-slate-600">
      <span className={`h-2.5 w-2.5 rounded-full ${dot}`} aria-hidden="true" />
      {label}
    </p>
  );
}
