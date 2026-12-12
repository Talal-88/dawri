import { Link, Outlet, useLocation } from 'react-router';

import { useAuth } from '../auth/useAuth';
import { LanguageSwitch } from '../i18n/LanguageSwitch';
import { useTranslation } from '../i18n/useTranslation';

// Staff and admin tools are English-only and always left to right.
const INTERNAL_PATHS = ['/staff', '/admin', '/login'];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const internal = INTERNAL_PATHS.some((path) => pathname.startsWith(path));

  return (
    <div className="flex min-h-dvh flex-col" {...(internal ? { dir: 'ltr', lang: 'en' } : {})}>
      <header className="bg-brand-700 text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link to="/" className="text-xl font-bold tracking-tight">
            {internal ? 'Dawri' : t('common.appName')}
          </Link>
          <div className="flex items-center gap-3 text-sm">
            {user ? (
              <>
                <span className="hidden text-brand-100 sm:inline">{user.full_name}</span>
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-lg px-2 py-1 ring-1 ring-brand-100/50 hover:bg-brand-800"
                >
                  {internal ? 'Log out' : t('common.logout')}
                </button>
              </>
            ) : (
              <span className="hidden text-brand-100 sm:inline">{t('common.tagline')}</span>
            )}
            {!internal && <LanguageSwitch />}
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
