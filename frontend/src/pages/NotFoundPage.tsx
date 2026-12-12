import { Link } from 'react-router';

import { useTranslation } from '../i18n/useTranslation';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <section className="py-16 text-center">
      <h1 className="text-3xl font-bold">{t('notFound.title')}</h1>
      <p className="mt-2 text-slate-600">{t('notFound.text')}</p>
      <Link
        to="/"
        className="mt-6 inline-block rounded-xl bg-brand-700 px-5 py-3 font-medium text-white hover:bg-brand-800"
      >
        {t('notFound.home')}
      </Link>
    </section>
  );
}
