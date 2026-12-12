import { lazy, Suspense } from 'react';

import { Spinner } from '../../components/ui';

// The admin panel (with its chart library) loads only when an admin opens it, so customers'
// phones never download it.
const AdminPage = lazy(() =>
  import('./AdminPage').then((module) => ({ default: module.AdminPage })),
);

export function LazyAdminPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <AdminPage />
    </Suspense>
  );
}
