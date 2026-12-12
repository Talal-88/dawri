import { Outlet, type RouteObject } from 'react-router';

import { AuthProvider } from './auth/AuthContext';
import { RequireStaff } from './auth/RequireStaff';
import { AppLayout } from './components/AppLayout';
import { LazyAdminPage } from './pages/admin/LazyAdminPage';
import { QrPosterPage } from './pages/admin/QrPosterPage';
import { JoinPage } from './pages/customer/JoinPage';
import { TicketPage } from './pages/customer/TicketPage';
import { DisplayPage } from './pages/display/DisplayPage';
import { HomePage } from './pages/HomePage';
import { LoginPage } from './pages/LoginPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { StaffPage } from './pages/staff/StaffPage';

export const routes: RouteObject[] = [
  {
    element: (
      <AuthProvider>
        <Outlet />
      </AuthProvider>
    ),
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <HomePage /> },
          { path: 'b/:slug', element: <JoinPage /> },
          { path: 't/:ticketId', element: <TicketPage /> },
          { path: 'login', element: <LoginPage /> },
          {
            path: 'staff',
            element: (
              <RequireStaff>
                <StaffPage />
              </RequireStaff>
            ),
          },
          {
            path: 'admin',
            element: (
              <RequireStaff roles={['admin']}>
                <LazyAdminPage />
              </RequireStaff>
            ),
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
      { path: 'display/:slug', element: <DisplayPage /> },
      {
        path: 'admin/poster/:branchId',
        element: (
          <RequireStaff roles={['admin']}>
            <QrPosterPage />
          </RequireStaff>
        ),
      },
    ],
  },
];
