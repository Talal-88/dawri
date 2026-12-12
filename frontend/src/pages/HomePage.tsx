import { Link } from 'react-router';

import { BackendStatus } from '../components/BackendStatus';
import { useTranslation } from '../i18n/useTranslation';

const areas = [
  { to: '/b/demo', key: 'customer' },
  { to: '/staff', key: 'staff' },
  { to: '/display/demo', key: 'display' },
  { to: '/admin', key: 'admin' },
];

export function HomePage() {
  const { t } = useTranslation();
  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-3xl font-bold tracking-tight">{t('home.title')}</h1>
        <p className="mt-2 max-w-prose text-slate-600">{t('home.intro')}</p>
        <div className="mt-3">
          <BackendStatus />
        </div>
      </section>
      <nav aria-label={t('home.areas')} className="grid gap-4 sm:grid-cols-2">
        {areas.map((area) => (
          <Link
            key={area.to}
            to={area.to}
            className="block min-h-11 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 hover:ring-brand-500"
          >
            <span className="text-lg font-semibold">{t(`home.${area.key}`)}</span>
            <span className="mt-1 block text-slate-600">{t(`home.${area.key}Text`)}</span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
