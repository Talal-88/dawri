import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';

import type { UserRole } from '../api/auth';
import { Card, Spinner } from '../components/ui';
import { useAuth } from './useAuth';

interface RequireStaffProps {
  children: ReactNode;
  /** Only these roles may see the page (default: staff and admins). */
  roles?: UserRole[];
}

/** Shows the page only to logged-in users with the right role; others go to the login page. */
export function RequireStaff({ children, roles = ['staff', 'admin'] }: RequireStaffProps) {
  const { status, user } = useAuth();
  const location = useLocation();

  if (status === 'loading') return <Spinner label="Checking your login" />;
  if (status === 'anonymous' || user === null) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  if (!roles.includes(user.role)) {
    return (
      <Card className="mx-auto max-w-md">
        <h1 className="text-xl font-semibold">Admins only</h1>
        <p className="mt-2 text-slate-600">Your account cannot open this page.</p>
      </Card>
    );
  }
  return children;
}
