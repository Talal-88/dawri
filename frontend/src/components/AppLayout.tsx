import { Link, Outlet } from 'react-router';

import { useAuth } from '../auth/useAuth';

export function AppLayout() {
  const { user, logout } = useAuth();
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="bg-brand-700 text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link to="/" className="text-xl font-bold tracking-tight">
            Dawri
          </Link>
          {user ? (
            <div className="flex items-center gap-3 text-sm">
              <span className="hidden text-brand-100 sm:inline">{user.full_name}</span>
              <button
                type="button"
                onClick={logout}
                className="rounded-lg px-2 py-1 ring-1 ring-brand-100/50 hover:bg-brand-800"
              >
                Log out
              </button>
            </div>
          ) : (
            <span className="text-sm text-brand-100">Virtual queue</span>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
